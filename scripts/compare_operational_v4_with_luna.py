"""Replay the exact operational V4 evidence contexts through Luna without DB writes."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from palgam_ai.application.analysis.adjudicate_evidence import validate_proposals
from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    LIMITS_RE,
    StoredEvidenceContext,
    _candidate,
    _identity_groups,
    _passes_axis_semantics,
    adjudicate_stored_contexts,
)
from palgam_ai.application.analysis.classify_commitment import classify_commitment_signal
from palgam_ai.application.analysis.score_candidate import AXIS_WEIGHTS, score_candidate
from palgam_ai.domain.analysis.adjudication import EvidenceDocument, EvidenceStance, SourceRole
from palgam_ai.domain.analysis.candidates import EvidenceAxis
from palgam_ai.domain.analysis.scoring import ScoringEvidence
from palgam_ai.infrastructure.analysis.openrouter import OPENCODEX_CHAT_COMPLETIONS_URL, configured_opencodex_model

REPO_ROOT = Path(__file__).resolve().parents[1]
RUN = REPO_ROOT / "data/research/seed-scoring/20260917"
MODEL = "gpt-5.6-luna"
RUN_VERSION = "issue31-validator-v2"
CHECKPOINT_NAMESPACE = "operational-v4-gpt-5.6-luna-v4"
AXES = ("Pain", "Attention", "Product", "Technology", "Commitment")


def main() -> int:
    entities_payload = _load(RUN / "entities.json")
    entities = {item["id"]: item for item in entities_payload["entities"]}
    old_judgments = _load(RUN / "judgments.json")["accepted"]
    old_assessment = _load(RUN / "assessment.json")
    old_results = {item["id"]: item for item in old_assessment["results"]}
    contexts, metadata = _replay_contexts(old_judgments, entities)
    model = configured_opencodex_model(model=MODEL, timeout_seconds=60)
    results = adjudicate_stored_contexts(
        RUN,
        contexts,
        entities,
        model,
        checkpoint_namespace=CHECKPOINT_NAMESPACE,
        workers=4,
        allow_deterministic_fallback=False,
    )
    report = _build_report(entities_payload["entities"], old_results, old_judgments, contexts, results, metadata)
    json_path = RUN / f"operational-v4-vs-luna-{RUN_VERSION}.json"
    markdown_path = RUN / f"operational-v4-vs-luna-{RUN_VERSION}.md"
    _write_once(json_path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    _write_once(markdown_path, _markdown(report))
    print(json.dumps({**report["summary"], "json": str(json_path), "markdown": str(markdown_path)}, ensure_ascii=False))
    return 0


def _replay_contexts(old_judgments: list[dict], entities: dict[str, dict]):
    contexts = []
    metadata = {}
    for old in old_judgments:
        page = _load(RUN / old["evidence"])
        text = page["text"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        identity = f"operational-v4-luna-v1\0{old['entity']}\0{old['axis']}\0{old['url']}\0{digest}"
        context_id = hashlib.sha256(identity.encode()).hexdigest()[:24]
        context = StoredEvidenceContext(
            context_id=context_id,
            candidate_id=old["entity"],
            title=entities[old["entity"]]["title"],
            axis=old["axis"],
            intent=old["stance"],
            url=old["url"],
            source_group=old["source_group"],
            source_role=old["source_role"],
            document_sha256=digest,
            document_path=old["evidence"],
            excerpt=_quote_centered_excerpt(text, old["quote"]),
        )
        contexts.append(context)
        metadata[context_id] = old
    return tuple(contexts), metadata


def _quote_centered_excerpt(text: str, quote: str, *, max_chars: int = 3_000) -> str:
    index = text.find(quote)
    if index < 0:
        return text[:max_chars]
    start = max(0, index - max_chars // 3)
    return text[start : start + max_chars]


def _build_report(entities, old_results, old_judgments, contexts, results, metadata):
    entities_by_id = {item["id"]: item for item in entities}
    context_by_id = {item.context_id: item for item in contexts}
    accepted_by_entity = defaultdict(list)
    replay_rows = []
    for result in results:
        old = metadata[result["context_id"]]
        context = context_by_id[result["context_id"]]
        page = _load(RUN / context.document_path)
        old_validation = _validate_old(old, context, page["text"], entities_by_id[context.candidate_id])
        judgments = result["judgments"]
        all_proposals = [
            *judgments,
            *result.get("semantic_rejections", []),
            *result.get("validation_rejections", []),
        ]
        revalidated, strict_failure_reasons = _revalidate_luna_proposals(
            all_proposals,
            context,
            page["text"],
            entities_by_id[context.candidate_id],
        )
        exact_proposals = [
            item for item in all_proposals if item["quote"] in page["text"] and item["axis"] == context.axis
        ]
        same_stance = any(item["stance"] == old["stance"] for item in revalidated)
        replay_rows.append(
            {
                "candidate_id": context.candidate_id,
                "axis": context.axis,
                "url": context.url,
                "old_stance": old["stance"],
                "old_proposed_by": old.get("proposed_by"),
                "old_quote": old["quote"],
                **old_validation,
                "luna_status": result["status"],
                "luna_same_stance": same_stance,
                "luna_judgments": revalidated,
                "strict_validation_status": "accepted" if revalidated else "rejected",
                "strict_failure_reasons": strict_failure_reasons,
                "luna_all_proposals": all_proposals,
                "luna_exact_proposals": exact_proposals,
                "luna_semantic_rejections": result.get("semantic_rejections", []),
                "luna_validation_rejections": result.get("validation_rejections", []),
            }
        )
        for judgment in revalidated:
            accepted_by_entity[context.candidate_id].append((judgment, old))

    candidates = []
    for entity in entities:
        candidate_id = entity["id"]
        evidence = []
        axes = {}
        accepted = accepted_by_entity[candidate_id]
        evidence.extend(_scoring_evidence(accepted))
        score = score_candidate(evidence)
        for axis in AXES:
            value = getattr(score, axis.lower())
            axes[axis] = {
                "old_rubric": old_results[candidate_id]["axes"][axis]["score"],
                "old_score_100": old_results[candidate_id]["axes"][axis]["score_value"],
                "score": value,
                "status": _axis_status(axis, accepted),
                "evidence_count": sum(judgment["axis"] == axis for judgment, _old in accepted),
                "coverage": 1.0 if value is not None else 0.0,
            }
        candidates.append(
            {
                "candidate_id": candidate_id,
                "title": entity["title"],
                "luna_coverage": round(
                    sum(
                        AXIS_WEIGHTS[EvidenceAxis(axis)]
                        for axis, value in axes.items()
                        if value["status"] != "UNASSESSED"
                    ),
                    2,
                ),
                "status": (
                    "ASSESSED" if any(value["status"] != "UNASSESSED" for value in axes.values()) else "UNASSESSED"
                ),
                "axes": axes,
            }
        )

    return {
        "schema": "palgam_ai.operational_v4_luna_replay.v2",
        "input_run": str(RUN),
        "model": MODEL,
        "run_version": RUN_VERSION,
        "proxy_endpoint": OPENCODEX_CHAT_COMPLETIONS_URL,
        "checkpoint_namespace": CHECKPOINT_NAMESPACE,
        "scope": "same operational V4 inputs; seed list and five customer-evidence axes only",
        "method": "Same 42 stored axis contexts from the 19 operational URLs; no deterministic fallback.",
        "summary": {
            "operational_urls": len({item["url"] for item in old_judgments}),
            "operational_judgments": len(old_judgments),
            "old_exact_quote_valid": sum(item["old_exact_quote_valid"] for item in replay_rows),
            "old_current_validation_pass": sum(item["old_current_validation_pass"] for item in replay_rows),
            "luna_contexts_with_proposal": sum(bool(item["luna_all_proposals"]) for item in replay_rows),
            "luna_exact_quote_proposals": sum(len(item["luna_exact_proposals"]) for item in replay_rows),
            "luna_replays_old_axis_and_stance": sum(
                any(
                    proposal["axis"] == item["axis"] and proposal["stance"] == item["old_stance"]
                    for proposal in item["luna_exact_proposals"]
                )
                for item in replay_rows
            ),
            "luna_accepted": sum(bool(item["luna_judgments"]) for item in replay_rows),
            "luna_same_stance": sum(item["luna_same_stance"] for item in replay_rows),
            "luna_failures": Counter(item["luna_status"] for item in replay_rows).get("failed", 0),
        },
        "candidates": candidates,
        "replay_rows": replay_rows,
    }


def _scoring_evidence(judgments_with_metadata):
    return [
        ScoringEvidence(
            axis=EvidenceAxis(judgment["axis"]),
            stance=EvidenceStance(judgment["stance"]),
            source_role=SourceRole(old["source_role"]),
            source_group=old["source_group"],
            independence=old["independence"],
            disclosure=old["ad_status"],
            limits_noted=bool(LIMITS_RE.search(judgment["quote"])) or judgment["stance"] == "counter",
            first_hand=old["first_hand"],
            commitment_signal=(
                classify_commitment_signal(judgment["quote"])
                if judgment["axis"] == "Commitment" and judgment["stance"] == "support"
                else None
            ),
        )
        for judgment, old in judgments_with_metadata
    ]


def _revalidate_luna_proposals(
    proposals: list[dict],
    context: StoredEvidenceContext,
    text: str,
    entity: dict,
) -> tuple[list[dict], list[str]]:
    candidates = [
        {
            "candidate_id": context.candidate_id,
            "axis": item.get("axis"),
            "stance": item.get("stance"),
            "quote": item.get("quote"),
            "document_sha256": context.document_sha256,
        }
        for item in proposals
        if item.get("axis") == context.axis and isinstance(item.get("quote"), str)
    ]
    validation = validate_proposals(
        json.dumps({"judgments": candidates}, ensure_ascii=False),
        _candidate(entity, context.url),
        EvidenceDocument(
            context.context_id,
            context.url,
            text,
            context.document_sha256,
            SourceRole(context.source_role),
        ),
        identity_groups=_identity_groups(entity),
    )
    accepted = [
        {
            "candidate_id": item.candidate_id,
            "axis": item.axis.value,
            "stance": item.stance.value,
            "quote": item.quote,
            "document_sha256": item.document_sha256,
            "source_url": item.source_url,
        }
        for item in validation.accepted
        if _passes_axis_semantics(
            item.axis.value,
            item.stance.value,
            item.quote,
            document_text=text,
        )
        and item.stance is not EvidenceStance.CONTEXT
    ]
    reasons = []
    if not accepted:
        if validation.error_category:
            reasons.append(validation.error_category)
        if validation.rejected_count:
            reasons.append("exact_quote_hash_candidate_or_source_validation_failed")
        if validation.accepted:
            reasons.append("axis_semantics_failed")
        if not candidates:
            reasons.append("model_returned_no_axis_proposal")
        if not reasons:
            reasons.append("strict_validation_rejected")
    return accepted, list(dict.fromkeys(reasons))


def _validate_old(old: dict, context: StoredEvidenceContext, text: str, candidate_payload: dict) -> dict:
    payload = json.dumps(
        {
            "judgments": [
                {
                    "candidate_id": context.candidate_id,
                    "axis": context.axis,
                    "stance": old["stance"],
                    "quote": old["quote"],
                    "document_sha256": context.document_sha256,
                }
            ]
        }
    )
    document = EvidenceDocument(
        document_id=context.context_id,
        source_url=context.url,
        content=text,
        content_sha256=context.document_sha256,
        source_role=SourceRole(context.source_role),
    )
    validation = validate_proposals(
        payload,
        _candidate(candidate_payload, context.url),
        document,
        identity_groups=_identity_groups(candidate_payload),
    )
    semantic = _passes_axis_semantics(
        context.axis,
        old["stance"],
        old["quote"],
        document_text=text,
    )
    return {
        "old_hash_valid": hashlib.sha256(text.encode()).hexdigest() == old["text_sha256"],
        "old_exact_quote_valid": old["quote"] in text,
        "old_semantic_valid": semantic,
        "old_current_validation_pass": bool(validation.accepted) and semantic,
    }


def _markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        "# 운영 V4와 Luna 동일 근거 재판독 비교",
        "",
        f"- 운영 URL: {summary['operational_urls']}개",
        f"- 운영 축 판정: {summary['operational_judgments']}개",
        f"- 기존 인용의 저장 근거 본문 정확 일치: {summary['old_exact_quote_valid']}개",
        f"- 기존 판정의 현재 검증 통과: {summary['old_current_validation_pass']}개",
        f"- Luna가 제안한 문맥: {summary['luna_contexts_with_proposal']}개",
        f"- Luna 제안 중 저장 근거 본문 정확 일치: {summary['luna_exact_quote_proposals']}개",
        f"- Luna가 운영 축·방향을 그대로 재현: {summary['luna_replays_old_axis_and_stance']}개",
        f"- Luna 채택: {summary['luna_accepted']}개",
        f"- Luna 동일 방향 판정: {summary['luna_same_stance']}개",
        f"- Luna 호출 실패: {summary['luna_failures']}개",
        f"- 모델/실행 버전: {report['model']} / {report['run_version']}",
        f"- 프록시: {report['proxy_endpoint']}",
        f"- 체크포인트: {report['checkpoint_namespace']}",
        "",
        "## 결론",
        "",
        "Luna 제안은 정확 인용·SHA-256·후보 귀속·출처 역할·축 의미 검증을 모두 통과한 경우만 채택했다. "
        "검증 제외는 실패 이유와 함께 JSON의 replay_rows에 보존했다. 미평가 축은 0이 아니라 `UNASSESSED`와 null이다.",
        "",
        "## 시드별 비교",
        "",
        "| 시드 | Luna coverage | 상태 |",
        "|---|---:|---|",
    ]
    for item in report["candidates"]:
        lines.append(f"| {item['title']} | {_display(item['luna_coverage'])} | {item['status']} |")
    lines.extend(["", "## 축별 비교", ""])
    for item in report["candidates"]:
        lines.extend(
            [
                f"### {item['title']}",
                "",
                "| 축 | 운영 루브릭 | 운영 점수(100) | Luna 점수(100) | 상태 | 근거 수 | coverage |",
                "|---|---:|---:|---:|---|---:|---:|",
            ]
        )
        for axis, value in item["axes"].items():
            lines.append(
                f"| {axis} | {_display(value['old_rubric'])} | {_display(value['old_score_100'])} | "
                f"{_display(value['score'])} | {value['status']} | {value['evidence_count']} | "
                f"{value['coverage']} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def _display(value):
    return "—" if value is None else value


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _axis_status(axis: str, judgments_with_metadata: list[tuple[dict, dict]]) -> str:
    items = [item for item, _metadata in judgments_with_metadata if item["axis"] == axis]
    supports = any(item["stance"] == "support" for item in items)
    counters = any(item["stance"] == "counter" for item in items)
    if supports:
        return "MIXED" if counters else "SUPPORTED"
    return "COUNTER_ONLY" if counters else "UNASSESSED"


def _write_once(path: Path, content: str) -> None:
    if path.exists():
        if path.read_text(encoding="utf-8") != content:
            raise FileExistsError(f"append-only artifact already exists with different content: {path}")
        return
    path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
