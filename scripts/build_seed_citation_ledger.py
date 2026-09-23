"""Build minimum citation coverage for evidence-ready frontier candidates."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from palgam_ai.application.analysis.adjudicate_evidence import _contains_alias
from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    FALLBACK_CUES,
    StoredEvidenceContext,
    load_stored_contexts,
)


def select_candidate_ids(
    contexts: tuple[StoredEvidenceContext, ...], *, limit: int, citations_per_seed: int
) -> tuple[str, ...]:
    """Choose only candidates that can meet the source-diverse citation floor."""

    groups_by_candidate: dict[str, set[str]] = defaultdict(set)
    for context in contexts:
        groups_by_candidate[context.candidate_id].add(context.source_group)
    eligible = [
        candidate_id
        for candidate_id, groups in groups_by_candidate.items()
        if len(groups) >= citations_per_seed
    ]
    ordered = sorted(eligible, key=lambda candidate_id: (-len(groups_by_candidate[candidate_id]), candidate_id))
    if len(ordered) < limit:
        raise ValueError(
            f"need {limit} candidates with {citations_per_seed} distinct source groups; found {len(ordered)}"
        )
    return tuple(ordered[:limit])


def choose_quote(context: StoredEvidenceContext, excerpt: str, identity_groups: list[list[str]]) -> str | None:
    """Return one exact, candidate-attributable readable line from a bounded excerpt."""

    lines = tuple(line.strip() for line in excerpt.splitlines() if line.strip())
    choices: list[tuple[int, int, str]] = []
    patterns = tuple(FALLBACK_CUES[context.axis].values())
    for index, line in enumerate(lines):
        if not 20 <= len(line) <= 500 or line.startswith(("#", "*", "[", "!")) or "http" in line:
            continue
        window = " ".join(lines[max(0, index - 1) : min(len(lines), index + 2)])
        if not _matches_identity_groups(window, identity_groups):
            continue
        priority = sum(bool(pattern.search(line)) for pattern in patterns)
        choices.append((priority, len(line), line))
    return max(choices, default=(0, 0, None))[2]


def build_ledger(run: Path, *, limit: int, citations_per_seed: int) -> dict[str, object]:
    """Select a fixed, citation-complete cohort without upgrading citations to scores."""

    contexts = load_stored_contexts(run)
    entities = {
        entity["id"]: entity
        for entity in json.loads((run / "entities.json").read_text(encoding="utf-8"))["entities"]
    }
    quote_by_context = {
        context.context_id: choose_quote(context, context.excerpt, _identity_groups(entities[context.candidate_id]))
        for context in contexts
    }
    quote_ready_contexts = tuple(context for context in contexts if quote_by_context[context.context_id] is not None)
    selected_ids = select_candidate_ids(quote_ready_contexts, limit=limit, citations_per_seed=citations_per_seed)
    by_candidate: dict[str, list[StoredEvidenceContext]] = defaultdict(list)
    for context in contexts:
        if context.candidate_id in selected_ids:
            by_candidate[context.candidate_id].append(context)

    seeds = []
    for candidate_id in selected_ids:
        entity = entities[candidate_id]
        citations = []
        seen_groups: set[str] = set()
        ordered_contexts = sorted(
            by_candidate[candidate_id], key=lambda item: (item.source_group, item.document_path, item.axis)
        )
        for context in ordered_contexts:
            if context.source_group in seen_groups:
                continue
            quote = quote_by_context[context.context_id]
            if quote is None:
                continue
            seen_groups.add(context.source_group)
            citations.append(
                {
                    "axis_context": context.axis,
                    "intent_context": context.intent,
                    "quote": quote,
                    "url": context.url,
                    "source_group": context.source_group,
                    "source_role": context.source_role,
                    "document_sha256": context.document_sha256,
                    "document_path": context.document_path,
                    "scoring_input": False,
                }
            )
            if len(citations) == citations_per_seed:
                break
        if len(citations) < citations_per_seed:
            raise ValueError(f"{candidate_id} lost citation coverage after quote validation")
        seeds.append(
            {
                "candidate_id": candidate_id,
                "title": entity["title"],
                "identity_level": entity["identity_level"],
                "citation_count": len(citations),
                "citations": citations,
            }
        )

    return {
        "schema": "palgam_ai.evidence_ready_seed_citation_ledger.v1",
        "source_run": str(run),
        "cohort_status": "EVIDENCE_READY_NOT_HUMAN_APPROVED",
        "detail": (
            "Each seed has source-diverse, exact citations for review. These citations establish provenance "
            "only and are not automatic evidence-axis scores or #32 market inputs."
        ),
        "seed_count": len(seeds),
        "minimum_distinct_citations_per_seed": citations_per_seed,
        "seeds": seeds,
    }


def _identity_groups(entity: dict) -> list[list[str]]:
    groups = entity.get("identity_alias_groups") or entity.get("identity_groups") or ()
    return [list(group) for group in groups if group]


def _matches_identity_groups(value: str, groups: list[list[str]]) -> bool:
    return bool(groups) and all(any(_contains_alias(value, alias) for alias in group) for group in groups)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--limit", type=int, default=14)
    parser.add_argument("--citations-per-seed", type=int, default=3)
    parser.add_argument("--output-name", default="evidence-ready-seed-citations-v1.json")
    args = parser.parse_args()

    output = args.run / args.output_name
    if output.exists():
        print(output)
        return 0
    ledger = build_ledger(args.run, limit=args.limit, citations_per_seed=args.citations_per_seed)
    output.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
