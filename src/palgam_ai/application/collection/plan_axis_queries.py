"""Plan equitable, bounded five-axis evidence queries without performing I/O."""

from __future__ import annotations

from palgam_ai.domain.analysis.candidates import CandidateEntity, EvidenceAxis, EvidenceIntent, EvidenceQuery

AXIS_TERMS = {
    EvidenceAxis.PAIN: ("불편 번거로움", "필요 없다"),
    EvidenceAxis.ATTENTION: ("최근 반응", "광고 협찬"),
    EvidenceAxis.PRODUCT: ("공식 출시 판매", "단종 판매중단"),
    EvidenceAxis.TECHNOLOGY: ("기능 사양", "성능 한계 단점"),
    EvidenceAxis.COMMITMENT: ("구매 후기", "반품 사용중단"),
}
TASK_CATEGORIES = {
    "청소": "청소기",
    "세탁": "세탁기",
    "주방": "주방가전",
    "수납": "수납",
    "공기": "공기청정기",
    "반려": "반려동물 용품",
    "조명·분위기": "프로젝터",
    "보안·센서": "스마트홈 센서",
    "착용·건강": "웨어러블",
    "제작": "3D 프린터",
}


def query_variants(candidate: CandidateEntity) -> tuple[tuple[str, str], ...]:
    """Build identity-preserving fallbacks without treating an empty result as zero evidence."""

    variants = [("brand_model", f"{candidate.brand} {candidate.product_or_model}")]
    if candidate.household_tasks:
        category = TASK_CATEGORIES.get(candidate.household_tasks[0], candidate.household_tasks[0])
        variants.extend((("brand_category", f"{candidate.brand} {category}"), ("generic_korean", category)))
    return tuple(variants)


def plan_axis_queries(candidates: tuple[CandidateEntity, ...], *, budget: int) -> tuple[EvidenceQuery, ...]:
    """Interleave candidates so any truncation gives each candidate comparable coverage."""

    if budget < 0:
        raise ValueError("budget must not be negative")
    if budget == 0:
        return ()
    ordered = tuple(sorted(candidates, key=lambda candidate: candidate.candidate_id))
    modes = tuple(
        (axis, intent, term)
        for axis, terms in AXIS_TERMS.items()
        for intent, term in zip((EvidenceIntent.SUPPORT, EvidenceIntent.COUNTER), terms, strict=True)
    )
    planned: list[EvidenceQuery] = []
    for round_index in range(len(modes)):
        for candidate_index, candidate in enumerate(ordered):
            axis, intent, term = modes[(round_index + candidate_index * 2) % len(modes)]
            shape, base = query_variants(candidate)[0]
            planned.append(
                EvidenceQuery(
                    candidate_id=candidate.candidate_id,
                    axis=axis,
                    intent=intent,
                    query_shape=shape,
                    query=f"{base} {term}",
                )
            )
            if len(planned) == budget:
                return tuple(planned)
    return tuple(planned)
