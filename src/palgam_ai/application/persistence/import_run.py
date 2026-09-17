"""Validate a file-only import run and render the agreed PostgreSQL load script.

The worker deliberately does not connect to PostgreSQL. PALGAM-BE owns Flyway and
the operator executes the generated script with the approved database account.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

CONTENT_LIMIT = 1_200
IMPORT_SCHEMA = "palgam_ai.import_run.v1"
REGISTERED_CHANNEL_CODES = frozenset(
    {
        "instagram",
        "youtube",
        "hacker_news",
        "github",
        "hugging_face",
        "naver_blog",
        "community_forum",
        "naver_search",
        "naver_shopping",
        "apple_app_store",
        "arxiv",
        "web_article",
        "naver_news",
        "wadiz",
        "kickstarter",
        "ces_innovation_award",
        "red_dot",
        "ces",
        "ifa",
    }
)
AXES = {"PAIN", "ATTENTION", "PRODUCT", "TECHNOLOGY", "COMMITMENT"}
ASSESSMENT_STATUSES = {"UNASSESSED", "INSUFFICIENT", "SUPPORTED", "MIXED", "COUNTER_ONLY"}


class ImportManifestError(ValueError):
    """The manifest does not satisfy the BE storage contract."""


@dataclass(frozen=True, slots=True)
class ImportSummary:
    blocks: int
    evidence: int
    skipped_evidence: int
    analyses: int
    output: Path


def build_import_sql(input_path: Path, output_path: Path) -> ImportSummary:
    """Read a manifest only, validate it, and write a transaction-safe SQL script."""
    if input_path.resolve() == output_path.resolve() or (
        input_path.exists() and output_path.exists() and input_path.samefile(output_path)
    ):
        raise ImportManifestError("input and output paths must be different")
    payload = _read(input_path)
    blocks = _validate_blocks(payload)
    sql, kept, skipped, analyses = _render(blocks)
    _write_output_without_symlinks(output_path, sql)
    return ImportSummary(len(blocks), kept, skipped, analyses, output_path)


def _read(path: Path) -> dict[str, Any]:
    """Load the JSON object without exposing its contents in errors."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportManifestError(f"cannot read import manifest: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema") != IMPORT_SCHEMA:
        raise ImportManifestError(f"schema must be {IMPORT_SCHEMA}")
    return payload


def _validate_blocks(payload: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """Validate stable Block identities and their nested import payloads."""
    blocks = payload.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ImportManifestError("blocks must be a non-empty list")
    keys: set[str] = set()
    for block in blocks:
        if not isinstance(block, dict):
            raise ImportManifestError("each block must be an object")
        _strings(block, "external_key", "title", "business_division")
        _nullable_strings(block, "summary")
        if len(block["external_key"]) > 200 or len(block["title"]) > 200 or block["external_key"] in keys:
            raise ImportManifestError("external_key/title invalid or external_key duplicated")
        keys.add(block["external_key"])
        keywords = block.get("keywords", [])
        if not isinstance(keywords, list) or not all(isinstance(item, str) for item in keywords):
            raise ImportManifestError("keywords must be a string list")
        _validate_evidence(block.get("evidence", []), block["external_key"])
        if "analysis" in block:
            _validate_analysis(block["analysis"], block["external_key"])
    return tuple(blocks)


def _validate_evidence(evidence: Any, key: str) -> None:
    """Validate only the Evidence fields that can become SQL rows."""
    if not isinstance(evidence, list):
        raise ImportManifestError(f"{key}: evidence must be a list")
    seen: set[tuple[str, str]] = set()
    for item in evidence:
        if not isinstance(item, dict):
            raise ImportManifestError(f"{key}: evidence item must be an object")
        _strings(item, "fetch_status", "channel_code", "source_url", "source_type", "collected_at")
        if item["fetch_status"] != "collected":
            continue
        _nullable_strings(item, "source_title", "content", "published_at")
        if item["channel_code"] not in REGISTERED_CHANNEL_CODES:
            raise ImportManifestError(f"{key}: unregistered channel_code {item['channel_code']}")
        if item["source_type"] not in {"ORIGINAL", "SEARCH_RESULT"}:
            raise ImportManifestError(f"{key}: invalid source_type")
        _timestamp(item["collected_at"], f"{key}: collected_at")
        if item.get("published_at") is not None:
            _timestamp(item["published_at"], f"{key}: published_at")
        identity = (item["source_type"], item["source_url"])
        if identity in seen:
            raise ImportManifestError(f"{key}: duplicate evidence source_type/source_url")
        seen.add(identity)


def _validate_analysis(analysis: Any, key: str) -> None:
    """Validate the nullable BE analysis contract and its complete axis set."""
    if not isinstance(analysis, dict):
        raise ImportManifestError(f"{key}: analysis must be an object")
    _strings(analysis, "analyzed_at")
    _timestamp(analysis["analyzed_at"], f"{key}: analyzed_at")
    if (
        isinstance(analysis.get("version"), bool)
        or not isinstance(analysis.get("version"), int)
        or analysis["version"] < 1
    ):
        raise ImportManifestError(f"{key}: analysis version must be positive")
    for field, low, high in (("overall_score", 0, 100), ("coverage", 0, 1)):
        value = analysis.get(field)
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high
        ):
            raise ImportManifestError(f"{key}: {field} is outside its BE range")
    axes = analysis.get("axes")
    axis_names = {axis.get("axis") for axis in axes if isinstance(axis, dict)} if isinstance(axes, list) else set()
    if not isinstance(axes, list) or len(axes) != 5 or axis_names != AXES:
        raise ImportManifestError(f"{key}: analysis must include the five BE axes")
    for axis in axes:
        _strings(axis, "axis", "status")
        _nullable_strings(axis, "rationale")
        if axis["status"] not in ASSESSMENT_STATUSES:
            raise ImportManifestError(f"{key}: invalid axis status")
        if axis.get("score") is not None and (
            isinstance(axis["score"], bool) or not isinstance(axis["score"], int) or not 1 <= axis["score"] <= 4
        ):
            raise ImportManifestError(f"{key}: axis score must be 1..4 or null")


def _strings(value: dict[str, Any], *fields: str) -> None:
    """Require non-empty string fields without coercing untrusted input."""
    if any(not isinstance(value.get(field), str) or not value[field] for field in fields):
        raise ImportManifestError(f"required non-empty string missing: {', '.join(fields)}")


def _nullable_strings(value: dict[str, Any], *fields: str) -> None:
    """Require nullable rendering fields to be strings when present."""
    if any(value.get(field) is not None and not isinstance(value[field], str) for field in fields):
        raise ImportManifestError(f"nullable string has an invalid type: {', '.join(fields)}")


def _timestamp(value: str, label: str) -> None:
    """Accept only timezone-aware ISO-8601 timestamps for TIMESTAMPTZ SQL."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ImportManifestError(f"{label} must be an ISO-8601 timestamp") from exc
    if parsed.utcoffset() is None:
        raise ImportManifestError(f"{label} must include a timezone offset")


def _write_output_without_symlinks(path: Path, content: str) -> None:
    """Write SQL through no-follow directory descriptors to reject link substitution."""
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        raise ImportManifestError("safe output creation requires O_NOFOLLOW support")
    try:
        directory_fd, filename = _open_output_parent(path, nofollow)
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | nofollow
            file_fd = os.open(filename, flags, 0o666, dir_fd=directory_fd)
            with os.fdopen(file_fd, "w", encoding="utf-8") as output:
                output.write(content)
        finally:
            os.close(directory_fd)
    except OSError as exc:
        raise ImportManifestError(f"cannot safely write SQL output: {exc}") from exc


def _open_output_parent(path: Path, nofollow: int) -> tuple[int, str]:
    """Open each existing output-directory component without following a symlink."""
    parts = path.parts
    if path.is_absolute():
        directory_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        components = parts[1:]
    else:
        directory_fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
        components = parts
    if not components or components[-1] in {"", ".", ".."}:
        os.close(directory_fd)
        raise OSError("output path must name a file")
    try:
        for component in components[:-1]:
            if component in {"", ".", ".."}:
                raise OSError("output path may not traverse parent directories")
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
    except BaseException:
        os.close(directory_fd)
        raise
    return directory_fd, components[-1]


def _render(blocks: tuple[dict[str, Any], ...]) -> tuple[str, int, int, int]:
    """Render independently recoverable SQL sections and safe summary counts."""
    chunks = [
        "-- Generated by palgam-ai import-run; this is not a Flyway migration.\n"
        "-- Raw documents remain in run files; SQL has bounded excerpts only."
    ]
    counts = [0, 0, 0]
    for block in blocks:
        sql, kept, skipped, analysis = _render_block(block)
        chunks.append(sql)
        counts[0] += kept
        counts[1] += skipped
        counts[2] += analysis
    return "\n\n".join(chunks) + "\n", *counts


def _render_block(block: dict[str, Any]) -> tuple[str, int, int, int]:
    """Render one Block's base and analysis persistence savepoints."""
    key = block["external_key"]
    evidence = [item for item in block.get("evidence", []) if item["fetch_status"] == "collected"]
    lines = [
        "DO $$",
        "BEGIN",
        "  BEGIN",
        "    INSERT INTO block (external_key, title, summary, business_division, keywords, created_at, updated_at)",
        f"    VALUES ({_q(key)}, {_q(block['title'])}, {_q(block.get('summary'))},",
        f"            {_q(block['business_division'])}, {_json(block.get('keywords', []))}, now(), now())",
        "    ON CONFLICT (external_key) WHERE external_key IS NOT NULL DO NOTHING;",
    ]
    for item in evidence:
        content = item.get("content")
        source_title = _q(item.get("source_title"))
        source_url = _q(item["source_url"])
        source_type = _q(item["source_type"])
        excerpt = _q(content[:CONTENT_LIMIT] if content else None)
        published_at = _q(item.get("published_at"))
        collected_at = _q(item["collected_at"])
        channel_code = _q(item["channel_code"])
        lines.extend(
            [
                "    INSERT INTO block_evidence (block_id, channel_id, source_title, source_url, source_type,"
                " content, published_at, collected_at)",
                f"    SELECT b.id, c.id, {source_title}, {source_url}, {source_type}, {excerpt},",
                f"           {published_at}::timestamptz, {collected_at}::timestamptz",
                f"    FROM block b JOIN channel c ON c.code = {channel_code} WHERE b.external_key = {_q(key)}",
                "    ON CONFLICT (block_id, source_type, md5(source_url)) DO NOTHING;",
            ]
        )
    lines.extend(
        [
            "  EXCEPTION WHEN OTHERS THEN",
            f"    RAISE WARNING 'PALGAM import failed for external_key %: %', {_q(key)}, SQLERRM;",
            "  END;",
        ]
    )
    analysis = block.get("analysis")
    if analysis:
        lines.extend(
            [
                "  BEGIN",
                *_render_analysis(key, analysis),
                "  EXCEPTION WHEN OTHERS THEN",
                f"    RAISE WARNING 'PALGAM analysis import failed for external_key %: %', {_q(key)}, SQLERRM;",
                "  END;",
            ]
        )
    lines.extend(
        [
            "END $$;",
        ]
    )
    return "\n".join(lines), len(evidence), len(block.get("evidence", [])) - len(evidence), int(bool(analysis))


def _render_analysis(key: str, analysis: dict[str, Any]) -> list[str]:
    """Render an immutable analysis version and its five axis rows."""
    overall_score = _q(analysis.get("overall_score"))
    coverage = _q(analysis.get("coverage"))
    analyzed_at = _q(analysis["analyzed_at"])
    lines = [
        "    INSERT INTO block_analysis (block_id, version, overall_score, coverage, lg_connection,"
        " why_trending, competitor_startup, analyzed_at)",
        f"    SELECT id, {analysis['version']}, {overall_score}::numeric, {coverage}::numeric,",
        f"           NULL, '[]'::jsonb, '[]'::jsonb, {analyzed_at}::timestamptz",
        f"    FROM block WHERE external_key = {_q(key)}",
        "    ON CONFLICT (block_id, version) DO NOTHING;",
    ]
    for axis in analysis["axes"]:
        lines.extend(
            [
                "    INSERT INTO block_axis_assessment (block_analysis_id, axis, score, status, rationale)",
                f"    SELECT a.id, {_q(axis['axis'])}, {_q(axis.get('score'))}::smallint, {_q(axis['status'])},",
                f"           {_q(axis.get('rationale'))}",
                "    FROM block_analysis a JOIN block b ON b.id = a.block_id",
                f"    WHERE b.external_key = {_q(key)} AND a.version = {analysis['version']}",
                "    ON CONFLICT (block_analysis_id, axis) DO NOTHING;",
            ]
        )
    return lines


def _q(value: object) -> str:
    """Return a PostgreSQL literal for already validated scalar input."""
    if value is None:
        return "NULL"
    return "'" + str(value).replace("'", "''") + "'"


def _json(value: object) -> str:
    """Render JSONB from validated structured values."""
    return _q(json.dumps(value, ensure_ascii=False)) + "::jsonb"
