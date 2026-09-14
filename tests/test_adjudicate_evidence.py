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


def test_adjudication_accepts_only_quote_hash_identity_and_server_owned_role() -> None:
    content = "A reviewer says Roborock Saros Z70 struggles with thick rugs."
    document = _document(content)
    raw = (
        '{"judgments":[{"candidate_id":"roborock-saros-z70","axis":"Technology",'
        '"stance":"counter","quote":"A reviewer says Roborock Saros Z70 struggles with thick rugs.",'
        f'"document_sha256":"{document.content_sha256}"}}]}}'
    )

    result = validate_proposals(raw, _candidate(), document)

    assert result.rejected_count == 0
    assert result.accepted[0].source_role is SourceRole.THIRD_PARTY
    assert result.accepted[0].quote == content


def test_adjudication_rejects_bad_json_unquoted_text_wrong_entity_and_tampered_document() -> None:
    document = _document("Roborock Saros Z70 is mentioned in this article.")
    invalid = validate_proposals("not json", _candidate(), document)
    bad_quote = validate_proposals(
        '{"judgments":[{"candidate_id":"wrong","axis":"Pain","stance":"support",'
        '"quote":"invented quote","document_sha256":"wrong"}]}',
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


class FailingModel:
    def propose(self, **_kwargs: object) -> str:
        raise RuntimeError("provider unavailable")


def test_model_transport_failure_preserves_document_and_returns_safe_category() -> None:
    result = adjudicate(FailingModel(), _candidate(), _document("Roborock Saros Z70 text."), prompt="fixture")

    assert result.accepted == ()
    assert result.error_category == "model_call_failed"
