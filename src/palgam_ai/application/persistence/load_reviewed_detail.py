"""Load a pre-reviewed V10/V11 detail bundle into BE-owned PostgreSQL.

No source collector, AI model, or migration is run while the transaction is open.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import psycopg

from palgam_ai.application.analysis.build_block_detail_v11_load_sql import (
    LoadBundleValidationError,
    assemble_bundle,
    render_sql,
)
from palgam_ai.application.analysis.load_enrichment import TEXT_FIELDS, validate_enrichment


class ReviewedLoadError(ValueError):
    """An unapproved, stale, or incompatible input must never reach BE."""


def _read(path: Path) -> Mapping[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ReviewedLoadError("cannot read reviewed input") from error
    if not isinstance(payload, dict):
        raise ReviewedLoadError("reviewed input must be an object")
    return payload


def prepare_reviewed_detail(
    detail: Path, market: Path, lg: Path, mapping: Path, enrichment: Path, approval: Path
) -> tuple[str, int]:
    """Bind a human approval to exactly these five immutable input files."""

    paths = {"detail": detail, "market": market, "lg": lg, "mapping": mapping, "enrichment": enrichment}
    review = _read(approval)
    digests = review.get("sha256")
    if (
        review.get("schema") != "palgam_ai.reviewed_detail_approval.v1"
        or review.get("decision") != "approved"
        or not isinstance(review.get("reviewer"), str)
        or not review["reviewer"].strip()
        or not isinstance(digests, dict)
        or set(digests) != set(paths)
    ):
        raise ReviewedLoadError("explicit approval of all reviewed detail inputs is required")
    for name, path in paths.items():
        try:
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise ReviewedLoadError("cannot read reviewed input") from error
        if digests[name] != actual:
            raise ReviewedLoadError("reviewed detail input changed after approval")
    if len({path.resolve() for path in (*paths.values(), approval)}) != len(paths) + 1:
        raise ReviewedLoadError("reviewed input paths must be distinct")

    rows = assemble_bundle(*(_read(paths[name]) for name in ("detail", "market", "lg", "mapping")))
    enriched = _read(enrichment)
    if set(enriched.get("rows", {})) != {row["candidate_id"] for row in rows}:
        raise ReviewedLoadError("enrichment candidate sets must agree exactly")
    for row in rows:
        if row["parent"]["status"] != "READY":
            raise ReviewedLoadError("only complete READY snapshots may be loaded")
        source = validate_enrichment(enriched, row["candidate_id"])
        for field in TEXT_FIELDS:
            if row["parent"][field] != source[field]["text"]:
                raise ReviewedLoadError("detail text differs from reviewed provenance")
    if not rows:
        raise ReviewedLoadError("reviewed detail bundle is empty")
    sql = render_sql(rows)
    if not sql.startswith("-- Generated deterministic V10+V11 load") or not sql.rstrip().endswith("COMMIT;"):
        raise ReviewedLoadError("detail SQL is not an atomic BE load")
    return sql, len(rows)


def load_reviewed_detail(
    detail: Path, market: Path, lg: Path, mapping: Path, enrichment: Path, approval: Path, dsn: str
) -> int:
    """Validate offline, then execute the existing idempotent BE load as one transaction.

    The SQL generator owns BEGIN/COMMIT. Connection autocommit prevents a driver
    wrapper transaction from obscuring a failed commit. DB exceptions are sanitized:
    SQL may contain quotations from untrusted originals or connection credentials.
    """

    if not dsn:
        raise ReviewedLoadError("database connection is not configured")
    try:
        sql, count = prepare_reviewed_detail(detail, market, lg, mapping, enrichment, approval)
    except (LoadBundleValidationError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, ReviewedLoadError):
            raise
        raise ReviewedLoadError("reviewed detail bundle failed validation") from error
    try:
        with psycopg.connect(dsn, autocommit=True, connect_timeout=10) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT version FROM flyway_schema_history WHERE success ORDER BY installed_rank DESC LIMIT 1"
                )
                row = cursor.fetchone()
                if row is None or not str(row[0]).isdigit() or int(row[0]) < 13:
                    raise ReviewedLoadError("BE Flyway V13 or newer is required")
                cursor.execute(
                    "SELECT to_regprocedure("
                    "'verify_block_detail_snapshot_input_bundle(bigint,character,character)')"
                )
                if cursor.fetchone()[0] is None:
                    raise ReviewedLoadError("BE detail idempotency contract is unavailable")
                cursor.execute(sql)
    except psycopg.Error as error:
        raise ReviewedLoadError("BE detail load failed; transaction rolled back") from error
    return count
