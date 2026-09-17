"""Append-only local reports for topic-gate decisions, outside the shared DB contract."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from palgam_ai.domain.analysis.topic_gate import TopicGateReport
from palgam_ai.infrastructure.persistence.atomic_file import publish_text_exclusive
from palgam_ai.infrastructure.persistence.run_layout import RunLayout


class FileTopicGateReportStore:
    """Persist the classification rationale and versioning needed for review."""

    def __init__(self, layout: RunLayout) -> None:
        self._layout = layout

    def save_if_absent(self, report: TopicGateReport) -> Path:
        digest = hashlib.sha256(report.topic_url.encode()).hexdigest()[:24]
        path = self._layout.topic_gate_reports_directory / f"{digest}.json"
        if path.exists():
            return path
        payload = asdict(report)
        payload["status"] = report.status.value
        payload["business_division"] = report.business_division.value if report.business_division else None
        payload["mega_trend_codes"] = [code.value for code in report.mega_trend_codes]
        publish_text_exclusive(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return path
