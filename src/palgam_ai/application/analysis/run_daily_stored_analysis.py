"""Generate an immutable five-axis report from a reviewed day's saved originals."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Protocol

from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    adjudicate_stored_contexts,
    build_issue_31_report,
    load_stored_contexts,
)
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.daily_lock import daily_lock
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class EvidenceModel(Protocol):
    def propose(self, *, prompt: str, schema: dict[str, object]) -> str: ...


def analyze_daily_saved_evidence(
    root: Path, run_date: date, model: EvidenceModel, *, policy: str = "strict-v2"
) -> dict[str, object]:
    """Never collect during analysis; reject source drift and incomplete checkpoints."""

    source_run = RunLayout(root, run_date, "daily-candidate-evidence").run_directory
    entities_path = source_run / "entities.json"
    entities_payload = json.loads(entities_path.read_text(encoding="utf-8"))
    entities = {item["id"]: item for item in entities_payload["entities"]}
    if not entities or any(not item.get("scoring_eligible") for item in entities.values()):
        raise ValueError("reviewed scoring-eligible daily entities are required")
    contexts = load_stored_contexts(source_run)
    if not contexts:
        raise ValueError("no verified stored originals for daily analysis")
    output = RunLayout(root, run_date, "daily-customer-analysis").run_directory
    with daily_lock(output):
        metadata = {
            "schema": "palgam_ai.daily_customer_analysis.v1",
            "source_entities_sha256": hashlib.sha256(entities_path.read_bytes()).hexdigest(),
            "model": getattr(model, "model", type(model).__name__),
            "source_contexts": [
                {"id": context.context_id, "sha256": context.document_sha256,
                 "candidate_id": context.candidate_id, "path": context.document_path}
                for context in contexts
            ],
            "policy": policy,
        }
        manifest = output / "inputs.json"
        expected = json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n"
        if not publish_text_exclusive(manifest, expected) and manifest.read_text(encoding="utf-8") != expected:
            raise ValueError("daily analysis input or policy changed after processing started")
        results = adjudicate_stored_contexts(
            source_run, contexts, entities, model, output_run=output, policy=policy,
            allow_deterministic_fallback=False,
        )
        report = build_issue_31_report(source_run, contexts, results, policy=policy)
        artifact = output / "issue-31-customer-evidence-immutable.json"
        serialized = json.dumps(report, ensure_ascii=False, sort_keys=True) + "\n"
        if not publish_text_exclusive(artifact, serialized) and artifact.read_text(encoding="utf-8") != serialized:
            raise ValueError("daily analysis report conflicts with an existing result")
        return {
            "candidates": len(report["seeds"]),
            "contexts": len(contexts),
            "accepted_judgments": report["summary"]["accepted_judgments"],
            "run_directory": str(output),
        }
