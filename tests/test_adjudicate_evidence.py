from __future__ import annotations

import hashlib

from palgam_ai.application.analysis.adjudicate_evidence import adjudicate, validate_proposals
from palgam_ai.domain.analysis.adjudication import EvidenceDocument, SourceRole
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention


def _candidate() -> CandidateEntity:
    return CandidateEntity(
        "roborock-saros-z70",
        "Roborock",
        "Saros Z70",
        ("청소",),
        (CandidateMention("topic", "https://example.test", "quote", None),),
    )


def _document(content: str) -> EvidenceDocument:
    return EvidenceDocument(
        "doc-1",
        "https://review.example/1",
        content,
        hashlib.sha256(content.encode()).hexdigest(),
        SourceRole.THIRD_PARTY,
    )


def _proposal(
    document: EvidenceDocument,
    *,
    axis: str,
    stance: str,
    quote: str,
    claim_type: str,
    applicability: str,
) -> str:
    return (
        '{"judgments":[{"candidate_id":"roborock-saros-z70","axis":"'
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
        + '","direct_experience":true}]}'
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
    assert result.accepted[0].direct_experience is True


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
    pain_document = _document("Roborock Saros Z70 makes 청소 less tiring.")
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


class FailingModel:
    def propose(self, **_kwargs: object) -> str:
        raise RuntimeError("provider unavailable")


def test_model_transport_failure_preserves_document_and_returns_safe_category() -> None:
    result = adjudicate(FailingModel(), _candidate(), _document("Roborock Saros Z70 text."), prompt="fixture")

    assert result.accepted == ()
    assert result.error_category == "model_call_failed"
