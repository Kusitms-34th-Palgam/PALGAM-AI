from __future__ import annotations

import hashlib
import json
from pathlib import Path

from palgam_ai.application.analysis.adjudicate_evidence import adjudicate, validate_proposals
from palgam_ai.domain.analysis.adjudication import ClaimType, EvidenceDocument, SourceRole
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention


def _candidate() -> CandidateEntity:
    return CandidateEntity(
        "roborock-saros-z70",
        "Roborock",
        "Saros Z70",
        ("청소",),
        (CandidateMention("topic", "https://example.test", "quote", None),),
    )


def _document(
    content: str,
    *,
    product_model_verified: bool = True,
    direct_experience_verified: bool = False,
    verified_claim_type: ClaimType | None = ClaimType.TECHNOLOGY_CAPABILITY,
) -> EvidenceDocument:
    return EvidenceDocument(
        "doc-1",
        "https://review.example/1",
        content,
        hashlib.sha256(content.encode()).hexdigest(),
        SourceRole.THIRD_PARTY,
        product_model_verified,
        direct_experience_verified,
        verified_claim_type,
    )


def _proposal(
    document: EvidenceDocument,
    *,
    candidate_id: str = "roborock-saros-z70",
    axis: str,
    stance: str,
    quote: str,
    claim_type: str,
    applicability: str,
    direct_experience: bool = True,
) -> str:
    return (
        '{"judgments":[{"candidate_id":"'
        + candidate_id
        + '","axis":"'
        + axis
        + '","stance":"'
        + stance
        + '","quote":"'
        + quote
        + '","document_sha256":"'
        + document.content_sha256
        + '","claim_type":"'
        + claim_type
        + '","applicability":"'
        + applicability
        + '","direct_experience":'
        + json.dumps(direct_experience)
        + "}]}"
    )


def test_adjudication_accepts_only_quote_hash_identity_and_server_owned_role() -> None:
    content = "A reviewer says Roborock Saros Z70 struggles with thick rugs."
    document = _document(content)
    raw = _proposal(
        document,
        axis="Technology",
        stance="counter",
        quote=content,
        claim_type="technology_capability",
        applicability="product_model",
    )

    result = validate_proposals(raw, _candidate(), document)

    assert result.rejected_count == 0
    assert result.accepted[0].source_role is SourceRole.THIRD_PARTY
    assert result.accepted[0].quote == content
    assert result.accepted[0].direct_experience is False


def test_adjudication_rejects_bad_json_unquoted_text_wrong_entity_and_tampered_document() -> None:
    document = _document("Roborock Saros Z70 is mentioned in this article.")
    invalid = validate_proposals("not json", _candidate(), document)
    bad_quote = validate_proposals(
        '{"judgments":[{"candidate_id":"wrong","axis":"Pain","stance":"support",'
        '"quote":"invented quote","document_sha256":"wrong","claim_type":"customer_pain",'
        '"applicability":"customer_task","direct_experience":false}]}',
        _candidate(),
        document,
    )
    tampered = EvidenceDocument(
        document.document_id,
        document.source_url,
        document.content,
        "tampered",
        document.source_role,
    )
    mismatch = validate_proposals('{"judgments":[]}', _candidate(), tampered)

    assert invalid.error_category == "invalid_json"
    assert bad_quote.accepted == () and bad_quote.rejected_count == 1
    assert mismatch.error_category == "document_hash_mismatch"


def test_adjudication_rejects_wrong_claim_scope_and_preserves_corrected_case_regressions() -> None:
    cases = (
        # Saros performance counter must not become Pain.
        ("Roborock Saros Z70 struggles with thick rugs.", "Pain", "customer_pain", "customer_task"),
        # SwitchBot feature copy is not evidence of a cleaning task pain.
        ("Roborock Saros Z70 supports scheduled cleaning.", "Pain", "customer_pain", "customer_task"),
        # An accessory or category proposal must not be declared product-model scoped.
        (
            "Roborock Saros Z70 accessory fits many vacuums.",
            "Technology",
            "technology_capability",
            "customer_task",
        ),
        (
            "Roborock Saros Z70 portable washer category performs well.",
            "Technology",
            "product_offering",
            "product_model",
        ),
        # A capability claim cannot be relabeled as direct purchase/adoption evidence.
        ("Roborock Saros Z70 moves objects before cleaning.", "Commitment", "technology_capability", "product_model"),
    )
    for content, axis, claim_type, applicability in cases:
        document = _document(content)
        result = validate_proposals(
            _proposal(
                document,
                axis=axis,
                stance="support",
                quote=content,
                claim_type=claim_type,
                applicability=applicability,
            ),
            _candidate(),
            document,
        )
        assert result.accepted == ()
        assert result.rejected_count == 1


def test_pain_requires_a_candidate_task_quote_and_other_axes_require_product_scope() -> None:
    pain_document = _document(
        "Roborock Saros Z70 makes 청소 less tiring.", verified_claim_type=ClaimType.CUSTOMER_PAIN
    )
    pain = validate_proposals(
        _proposal(
            pain_document,
            axis="Pain",
            stance="support",
            quote=pain_document.content,
            claim_type="customer_pain",
            applicability="customer_task",
        ),
        _candidate(),
        pain_document,
    )
    assert len(pain.accepted) == 1


def test_adjudication_uses_server_owned_direct_experience_and_product_scope() -> None:
    content = "Roborock Saros Z70 accessory fits many vacuums."
    unverified = _document(content, product_model_verified=False, direct_experience_verified=False)
    proposal = _proposal(
        unverified,
        axis="Technology",
        stance="support",
        quote=content,
        claim_type="technology_capability",
        applicability="product_model",
        direct_experience=True,
    )

    assert validate_proposals(proposal, _candidate(), unverified).accepted == ()

    verified = _document(
        "A reviewer used Roborock Saros Z70 to clean a rug.",
        product_model_verified=True,
        direct_experience_verified=True,
    )
    accepted = validate_proposals(
        _proposal(
            verified,
            axis="Technology",
            stance="support",
            quote=verified.content,
            claim_type="technology_capability",
            applicability="product_model",
            direct_experience=False,
        ),
        _candidate(),
        verified,
    )
    assert accepted.accepted[0].direct_experience is True


def test_adjudication_rejects_a_self_consistent_model_claim_that_conflicts_with_quote_bound_metadata() -> None:
    document = _document(
        "A reviewer tested Roborock Saros Z70 object pickup performance.",
        verified_claim_type=ClaimType.TECHNOLOGY_CAPABILITY,
    )
    result = validate_proposals(
        _proposal(
            document,
            axis="Commitment",
            stance="support",
            quote=document.content,
            claim_type="purchase_or_adoption",
            applicability="product_model",
        ),
        _candidate(),
        document,
    )

    assert result.accepted == ()
    assert result.rejected_count == 1


def test_duplicate_direct_experience_self_reports_have_the_same_server_owned_result_in_both_orders() -> None:
    document = _document("Roborock Saros Z70 cleans rugs.", direct_experience_verified=False)
    proposed_true = json.loads(
        _proposal(
            document,
            axis="Technology",
            stance="support",
            quote=document.content,
            claim_type="technology_capability",
            applicability="product_model",
            direct_experience=True,
        )
    )["judgments"][0]
    proposed_false = {**proposed_true, "direct_experience": False}
    forward = validate_proposals(json.dumps({"judgments": [proposed_true, proposed_false]}), _candidate(), document)
    reverse = validate_proposals(json.dumps({"judgments": [proposed_false, proposed_true]}), _candidate(), document)

    assert forward == reverse
    assert forward.accepted[0].direct_experience is False


def test_claim_audit_fixture_preserves_all_nine_research_corrections() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "claim_audit_corrections.json"
    cases = json.loads(fixture_path.read_text(encoding="utf-8"))

    assert len(cases) == 9
    for case in cases:
        candidate_id, brand, product_or_model, household_tasks = case["candidate"]
        candidate = CandidateEntity(
            candidate_id,
            brand,
            product_or_model,
            tuple(household_tasks),
            (CandidateMention("fixture", "https://example.test", "quote", None),),
        )
        document = EvidenceDocument(
            case["id"],
            "https://example.test/article",
            case["quote"],
            hashlib.sha256(case["quote"].encode()).hexdigest(),
            SourceRole(case["source_role"]),
            product_model_verified=case["product_model_verified"],
            direct_experience_verified=case["direct_experience"],
            verified_claim_type=ClaimType(case["claim_type"]),
        )
        result = validate_proposals(
            _proposal(
                document,
                candidate_id=candidate.candidate_id,
                axis=case["axis"],
                stance="counter" if case["id"] == "saros-technology-counter-is-not-pain" else "support",
                quote=case["quote"],
                claim_type=case["claim_type"],
                applicability=case["applicability"],
                direct_experience=case["direct_experience"],
            ),
            candidate,
            document,
        )

        assert bool(result.accepted) is case["accepted"], case["id"]
        if result.accepted:
            assert result.accepted[0].source_role.value == case["source_role"]
            assert result.accepted[0].direct_experience is case["direct_experience"]


def test_adjudication_allows_candidate_identity_in_one_adjacent_line() -> None:
    content = "Roborock Saros Z70 review\nIt often struggles with thick rugs after testing."
    document = _document(content)
    raw = _proposal(
        document,
        axis="Technology",
        stance="counter",
        quote="It often struggles with thick rugs after testing.",
        claim_type="technology_capability",
        applicability="product_model",
    )

    result = validate_proposals(raw, _candidate(), document)

    assert result.rejected_count == 0
    assert result.accepted[0].quote == "It often struggles with thick rugs after testing."


def test_adjudication_accepts_configured_identity_groups_with_korean_particles() -> None:
    content = "하이얼 3개의 드럼을 장착한 세탁기가 화제를 모으고 있습니다."
    document = _document(content, verified_claim_type=ClaimType.ATTENTION_SIGNAL)
    raw = _proposal(
        document,
        axis="Attention",
        stance="support",
        quote=content,
        claim_type="attention_signal",
        applicability="product_model",
    )

    result = validate_proposals(
        raw,
        _candidate(),
        document,
        identity_groups=[["하이얼", "haier"], ["드럼", "세탁기"]],
    )

    assert result.rejected_count == 0
    assert result.accepted[0].axis.value == "Attention"


class FailingModel:
    def propose(self, **_kwargs: object) -> str:
        raise RuntimeError("provider unavailable")


def test_model_transport_failure_preserves_document_and_returns_safe_category() -> None:
    result = adjudicate(FailingModel(), _candidate(), _document("Roborock Saros Z70 text."), prompt="fixture")

    assert result.accepted == ()
    assert result.error_category == "model_call_failed"
