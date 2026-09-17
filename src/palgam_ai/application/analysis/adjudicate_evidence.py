"""Validate structured model proposals against the immutable evidence document."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Protocol

from palgam_ai.domain.analysis.adjudication import (
    AcceptedJudgment,
    AdjudicationResult,
    Applicability,
    ClaimType,
    EvidenceDocument,
    EvidenceStance,
)
from palgam_ai.domain.analysis.candidates import CandidateEntity, EvidenceAxis

ADJUDICATION_JSON_SCHEMA = {
    "type": "object",
    "required": ["judgments"],
    "properties": {
        "judgments": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "candidate_id",
                    "axis",
                    "stance",
                    "quote",
                    "document_sha256",
                    "claim_type",
                    "applicability",
                    "direct_experience",
                ],
                "properties": {
                    "candidate_id": {"type": "string"},
                    "axis": {"enum": [axis.value for axis in EvidenceAxis]},
                    "stance": {"enum": [stance.value for stance in EvidenceStance]},
                    "quote": {"type": "string", "minLength": 1},
                    "document_sha256": {"type": "string"},
                    "claim_type": {"enum": [claim.value for claim in ClaimType]},
                    "applicability": {"enum": [scope.value for scope in Applicability]},
                    "direct_experience": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
        }
    },
    "additionalProperties": False,
}


class AnalysisModel(Protocol):
    """Production providers return a JSON string; CI can use a fixed fake."""

    def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
        """Return JSON only. Transport retries and credentials belong in infrastructure."""


def adjudicate(
    model: AnalysisModel,
    candidate: CandidateEntity,
    document: EvidenceDocument,
    *,
    prompt: str,
) -> AdjudicationResult:
    """Call one model and fail closed if its proposal cannot be verified."""

    try:
        raw = model.propose(prompt=prompt, schema=ADJUDICATION_JSON_SCHEMA)
    except Exception:
        return AdjudicationResult((), 0, "model_call_failed")
    return validate_proposals(raw, candidate, document)


def validate_proposals(raw: str, candidate: CandidateEntity, document: EvidenceDocument) -> AdjudicationResult:
    """Accept only exact, attributable, candidate-specific quotes from the source text."""

    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return AdjudicationResult((), 0, "invalid_json")
    judgments = payload.get("judgments") if isinstance(payload, dict) else None
    if not isinstance(judgments, list):
        return AdjudicationResult((), 0, "invalid_schema")

    actual_hash = hashlib.sha256(document.content.encode()).hexdigest()
    if actual_hash != document.content_sha256:
        return AdjudicationResult((), len(judgments), "document_hash_mismatch")
    accepted: list[AcceptedJudgment] = []
    rejected = 0
    seen: set[tuple[EvidenceAxis, EvidenceStance, str]] = set()
    for item in judgments:
        judgment = _validated_item(item, candidate, document)
        if judgment is None:
            rejected += 1
            continue
        identity = (judgment.axis, judgment.stance, judgment.quote)
        if identity not in seen:
            accepted.append(judgment)
            seen.add(identity)
    return AdjudicationResult(tuple(accepted), rejected)


def _validated_item(item: object, candidate: CandidateEntity, document: EvidenceDocument) -> AcceptedJudgment | None:
    required_keys = {
        "candidate_id",
        "axis",
        "stance",
        "quote",
        "document_sha256",
        "claim_type",
        "applicability",
        "direct_experience",
    }
    if not isinstance(item, dict) or set(item) != required_keys:
        return None
    if item.get("candidate_id") != candidate.candidate_id or item.get("document_sha256") != document.content_sha256:
        return None
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote.strip() or quote not in document.content:
        return None
    if not _names_candidate(quote, candidate):
        return None
    try:
        axis = EvidenceAxis(item["axis"])
        stance = EvidenceStance(item["stance"])
        claim_type = ClaimType(item["claim_type"])
        applicability = Applicability(item["applicability"])
    except (KeyError, ValueError, TypeError):
        return None
    if (
        not isinstance(item["direct_experience"], bool)
        or claim_type is not document.verified_claim_type
        or not _is_compatible(axis, applicability, quote, candidate, document)
    ):
        return None
    return AcceptedJudgment(
        candidate_id=candidate.candidate_id,
        document_id=document.document_id,
        document_sha256=document.content_sha256,
        axis=axis,
        stance=stance,
        quote=quote,
        source_role=document.source_role,
        claim_type=document.verified_claim_type,
        applicability=applicability,
        direct_experience=document.direct_experience_verified,
    )


_EXPECTED_CLAIM = {
    EvidenceAxis.PAIN: ClaimType.CUSTOMER_PAIN,
    EvidenceAxis.ATTENTION: ClaimType.ATTENTION_SIGNAL,
    EvidenceAxis.PRODUCT: ClaimType.PRODUCT_OFFERING,
    EvidenceAxis.TECHNOLOGY: ClaimType.TECHNOLOGY_CAPABILITY,
    EvidenceAxis.COMMITMENT: ClaimType.PURCHASE_OR_ADOPTION,
}


def _is_compatible(
    axis: EvidenceAxis,
    applicability: Applicability,
    quote: str,
    candidate: CandidateEntity,
    document: EvidenceDocument,
) -> bool:
    """Reject known invalid scope conversions without pretending to infer semantics."""

    if document.verified_claim_type is not _EXPECTED_CLAIM[axis]:
        return False
    if axis is EvidenceAxis.PAIN:
        task_tokens = {token for task in candidate.household_tasks for token in _tokens(task)}
        return applicability is Applicability.CUSTOMER_TASK and bool(task_tokens & set(_tokens(quote)))
    return applicability is Applicability.PRODUCT_MODEL and document.product_model_verified


def _names_candidate(quote: str, candidate: CandidateEntity) -> bool:
    # Substring matching attaches a quote about T300 to candidate T30, so both sides are
    # tokenized and compared as whole tokens.
    quote_tokens = set(_tokens(quote))
    brand_tokens = _tokens(candidate.brand)
    model_tokens = _tokens(candidate.product_or_model)
    if not brand_tokens or not any(token in quote_tokens for token in brand_tokens):
        return False
    distinctive_model_tokens = [token for token in model_tokens if any(character.isdigit() for character in token)]
    required = distinctive_model_tokens or model_tokens
    return bool(required) and any(token in quote_tokens for token in required)


def _tokens(value: str) -> list[str]:
    return [token for token in re.split(r"[^0-9a-z가-힣]+", value.casefold()) if len(token) > 1]
