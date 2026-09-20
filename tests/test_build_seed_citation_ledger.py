from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_seed_citation_ledger import choose_quote, select_candidate_ids

from palgam_ai.application.analysis.adjudicate_stored_evidence import StoredEvidenceContext


def test_select_candidate_ids_requires_distinct_source_groups_per_seed() -> None:
    contexts = tuple(
        _context(candidate_id, group)
        for candidate_id, groups in {
            "first": ("a.example", "b.example", "c.example"),
            "second": ("a.example", "b.example"),
            "third": ("a.example", "b.example", "c.example", "d.example"),
        }.items()
        for group in groups
    )

    assert select_candidate_ids(contexts, limit=2, citations_per_seed=3) == ("third", "first")


def test_choose_quote_requires_candidate_identity_in_the_bounded_context() -> None:
    context = _context("roborock saros z70", "review.example")
    excerpt = "Roborock Saros Z70 robot vacuum\nThe device automatically lifts its mop on carpet."

    assert choose_quote(context, excerpt, [["Roborock"], ["Saros Z70"]]) == (
        "The device automatically lifts its mop on carpet."
    )


def _context(candidate_id: str, source_group: str) -> StoredEvidenceContext:
    return StoredEvidenceContext(
        context_id=f"{candidate_id}-{source_group}",
        candidate_id=candidate_id,
        title=candidate_id,
        axis="Technology",
        intent="support",
        url=f"https://{source_group}/article",
        source_group=source_group,
        source_role="third_party",
        document_sha256="hash",
        document_path="pages/example.json",
        excerpt="",
    )
