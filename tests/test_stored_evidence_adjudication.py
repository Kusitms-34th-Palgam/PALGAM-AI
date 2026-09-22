from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from palgam_ai.application.analysis.adjudicate_evidence import validate_proposals
from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    AXES,
    POLICIES,
    StoredEvidenceContext,
    _normalize_requested_proposals,
    _passes_axis_semantics,
    _policy_semantics,
    adjudicate_stored_contexts,
    bounded_identity_context,
    build_issue_31_report,
    capture_paired_proposals,
    evaluate_policy_fixture_cases,
    load_stored_contexts,
    replay_paired_proposals,
    write_issue_31_artifacts,
)
from palgam_ai.application.analysis.classify_commitment import classify_commitment_signal
from palgam_ai.application.analysis.extract_structured_evidence import extract_structured_evidence
from palgam_ai.domain.analysis.adjudication import EvidenceDocument, SourceRole, claim_type_for_axis
from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention, EvidenceAxis
from palgam_ai.domain.analysis.scoring import CommitmentSignal

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from run_issue_31_openrouter_batch import METADATA_NAME, load_candidate_manifest, prepare_run  # noqa: E402
from run_issue_31_policy_experiment import _seed_proposals, _validate_output_root  # noqa: E402

from palgam_ai.application.analysis.adjudicate_stored_evidence import (
    coverage_adjusted_detail_e5_score,
    detail_e5_score,
    provisional_detail_e5_score,
)

FIXTURES = Path(__file__).parent / "fixtures"
SEVEN_CANDIDATE_IDS = (
    "apple-tv",
    "dyson-360-vis-nav",
    "dyson-v15-detect",
    "philips-hue",
    "roborock-saros-10r",
    "shark-wandvac",
    "xiaomi-dust-mite-vacuum-cleaner",
)


def test_policy_precision_fixture_has_hard_guard_and_confusion_metrics() -> None:
    payload = json.loads((FIXTURES / "e5_policy_precision_cases.json").read_text(encoding="utf-8"))
    assert len(payload["cases"]) >= 20

    expected_matrices = {
        "strict-v2": {"tp": 10, "fp": 0, "tn": 19, "fn": 3},
        "context-v1": {"tp": 10, "fp": 0, "tn": 19, "fn": 3},
        "fallback-v1": {"tp": 11, "fp": 0, "tn": 19, "fn": 2},
        "context-fallback-v1": {"tp": 11, "fp": 0, "tn": 19, "fn": 2},
        "counter-zero-v1": {"tp": 11, "fp": 0, "tn": 19, "fn": 2},
    }
    for policy, expected in expected_matrices.items():
        metrics = evaluate_policy_fixture_cases(payload["cases"], policy)
        assert {key: metrics[key] for key in expected} == expected
        assert metrics["tp"] + metrics["fp"] + metrics["tn"] + metrics["fn"] == len(payload["cases"])
        assert metrics["hard_guard_failures"] == []
        assert metrics["eligible_for_selection"] is True


def test_strict_policy_does_not_admit_fallback_fixture() -> None:
    payload = json.loads((FIXTURES / "e5_policy_precision_cases.json").read_text(encoding="utf-8"))
    metrics = evaluate_policy_fixture_cases(payload["cases"], "strict-v2")

    assert metrics["fn"] >= 1


@pytest.mark.parametrize("policy", sorted(POLICIES))
def test_apple_tv_hardware_identity_confounders_are_hard_guards_for_every_policy(policy: str) -> None:
    payload = json.loads((FIXTURES / "e5_policy_precision_cases.json").read_text(encoding="utf-8"))
    cases = [
        case
        for case in payload["cases"]
        if case["name"].startswith("apple_tv_") or case["name"] == "iphone_remote_usage_commitment"
    ]

    metrics = evaluate_policy_fixture_cases(cases, policy)

    assert metrics["hard_guard_failures"] == []
    assert {item["name"] for item in metrics["cases"] if item["accepted"]} == {
        "apple_tv_4k_six_month_use",
        "apple_tv_siri_remote_pain",
    }


@pytest.mark.parametrize("policy", sorted(POLICIES))
def test_replay_v2_03_residual_apple_tv_quotes_are_hard_rejected(policy: str) -> None:
    payload = json.loads((FIXTURES / "e5_policy_precision_cases.json").read_text(encoding="utf-8"))
    residuals = [case for case in payload["cases"] if case["name"].startswith("replay_v2_03_")]

    metrics = evaluate_policy_fixture_cases(residuals, policy)

    assert len(residuals) == 6
    assert metrics["hard_guard_failures"] == []
    assert not any(item["accepted"] for item in metrics["cases"])


def test_report_revalidation_cannot_resurrect_context_bound_apple_tv_service_pain(tmp_path) -> None:
    quote = "또한, 일부 자막은 읽기 어려울 수 있습니다."
    text = (
        "Apple TV+에서 자막 설정을 조정할 수 있습니다. "
        + quote
        + " Apple TV 4K에서도 같은 서비스 자막을 표시합니다."
    )
    digest = hashlib.sha256(text.encode()).hexdigest()
    entity = {
        "id": "apple-tv", "title": "Apple TV", "identity_level": "product", "scoring_eligible": True,
        "exclusion_reason": None, "identity_groups": [["apple"], ["tv"]],
        "identity_confounder_aliases": ["Apple TV+", "Apple TV 앱", "iPhone remote"],
        "customer_hardware_aliases": ["Apple TV 4K", "Siri Remote"],
    }
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "apple-tv.json").write_text(json.dumps({"text": text}), encoding="utf-8")
    (tmp_path / "entities.json").write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    (tmp_path / "related-original-urls-by-seed.json").write_text(
        json.dumps({"total_related_originals": 1, "seeds": [{"candidate_id": "apple-tv", "related_originals": []}]}),
        encoding="utf-8",
    )
    context = StoredEvidenceContext(
        context_id="apple-service", candidate_id="apple-tv", title="Apple TV", axis="Pain", intent="support",
        document_path="pages/apple-tv.json", url="https://example.test/apple-tv", source_group="example.test",
        source_role="third_party", document_sha256=digest, excerpt=text,
    )
    forged_accepted = {
        "candidate_id": "apple-tv", "axis": "Pain", "document_path": context.document_path, "status": "accepted",
        "judgments": [{"candidate_id": "apple-tv", "axis": "Pain", "stance": "support", "quote": quote,
                       "document_sha256": digest, "source_url": context.url, "claim_type": "pain",
                       "applicability": "customer_task", "direct_experience": False}],
        "semantic_rejections": [], "validation_rejections": [], "normalized_model_fields": [],
    }

    report = build_issue_31_report(tmp_path, (context,), (forged_accepted,), policy="broad-evidence-v2")

    assert report["summary"]["accepted_judgments"] == 0
    assert report["seeds"][0]["verified_judgments"] == []


def test_paired_capture_calls_once_and_replays_exact_raw_response(tmp_path) -> None:
    context = StoredEvidenceContext(
        context_id="paired",
        candidate_id="aster",
        title="Aster",
        axis="Technology",
        intent="support",
        document_path="pages/aster.json",
        url="https://example.test/aster",
        source_group="example.test",
        source_role="third_party",
        document_sha256="a" * 64,
        excerpt="Aster knob has automatic shutoff.",
    )

    class Model:
        last_model = "luna"
        calls = 0

        def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
            self.calls += 1
            assert "policy acceptance" in prompt
            return '{"judgments":[]}'

    model = Model()
    proposals = capture_paired_proposals((context,), model, provider="opencodex", model_name="luna")
    assert model.calls == 1 and proposals[0]["raw_model_json"] == '{"judgments":[]}'
    page = tmp_path / "pages"
    page.mkdir()
    (page / "aster.json").write_text(json.dumps({"text": "Aster knob has automatic shutoff."}), encoding="utf-8")
    entities = {"aster": {"id": "aster", "title": "Aster", "identity_groups": [["aster"]]}}
    results = replay_paired_proposals(
        tmp_path, (context,), entities, proposals, policy="strict-v2"
    )
    assert results[0]["proposal_provenance"]["raw_model_json_sha256"]
    changed = ({**proposals[0], "source_sha256": "b" * 64},)
    with pytest.raises(ValueError, match="source hash mismatch"):
        replay_paired_proposals(
            tmp_path, (context,), entities, changed, policy="strict-v2"
        )


def _attention_replay_fixture(
    tmp_path,
    quote: str,
    *,
    candidate_id: str = "dyson-v15",
    title: str = "Dyson V15",
    identity_groups: list[list[str]] | None = None,
    document_text: str | None = None,
    raw_model_json: str | None = None,
) -> tuple[Path, tuple[StoredEvidenceContext, ...], dict[str, dict], tuple[dict, ...]]:
    identity_groups = identity_groups or [["dyson"], ["v15"]]
    text = document_text if document_text is not None else quote
    digest = hashlib.sha256(text.encode()).hexdigest()
    entity = {
        "id": candidate_id,
        "title": title,
        "identity_level": "product",
        "scoring_eligible": True,
        "exclusion_reason": None,
        "identity_groups": identity_groups,
    }
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "dyson-v15.json").write_text(json.dumps({"text": text}), encoding="utf-8")
    (tmp_path / "entities.json").write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    (tmp_path / "related-original-urls-by-seed.json").write_text(
        json.dumps({"total_related_originals": 1, "seeds": [{"candidate_id": candidate_id, "related_originals": []}]}),
        encoding="utf-8",
    )
    context = StoredEvidenceContext(
        context_id="attention", candidate_id=candidate_id, title=title, axis="Attention", intent="support",
        document_path="pages/dyson-v15.json", url="https://example.test/dyson-v15", source_group="example.test",
        source_role="third_party", document_sha256=digest, excerpt=text,
    )
    proposal = {
        "context_id": context.context_id,
        "source_sha256": digest,
        "model": "fixture",
        "prompt_sha256": "a" * 64,
        "transport_error_category": None,
        "raw_model_json": raw_model_json or json.dumps({"judgments": [{
            "candidate_id": candidate_id, "axis": "Attention", "stance": "support", "quote": quote,
            "document_sha256": digest, "claim_type": "attention", "applicability": "product_model",
            "direct_experience": False,
        }]}),
    }
    return tmp_path, (context,), {candidate_id: entity}, (proposal,)


def _structured_axis_fixture(tmp_path, payload: object, axis: str, *, quote: str | None = None, mutate_context=None):
    return _structured_attention_fixture(
        tmp_path, payload, axis=axis, quote=quote, mutate_context=mutate_context
    )


def _structured_attention_fixture(
    tmp_path, payload: object, *, axis: str = "Attention", quote: str | None = None, mutate_context=None
):
    """Build an immutable retailer-like page and its extractor-owned context."""
    text = json.dumps(payload, ensure_ascii=False)
    digest = hashlib.sha256(text.encode()).hexdigest()
    entity = {
        "id": "acme-x1", "title": "Acme X1", "identity_level": "product", "scoring_eligible": True,
        "exclusion_reason": None, "identity_groups": [["acme"], ["x1"]],
    }
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "product.json").write_text(json.dumps({"text": text}), encoding="utf-8")
    (tmp_path / "entities.json").write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    (tmp_path / "related-original-urls-by-seed.json").write_text(
        json.dumps({"total_related_originals": 1, "seeds": [{"candidate_id": "acme-x1", "related_originals": []}]}),
        encoding="utf-8",
    )
    evidence = extract_structured_evidence(
        text, entity, source_url="https://retailer.test/product", document_sha256=digest
    )
    attention = next(item for item in evidence if item.axis == axis)
    context = StoredEvidenceContext(
        context_id="structured-attention", candidate_id="acme-x1", title="Acme X1", axis=axis,
        intent="support", url="https://retailer.test/product", source_group="retailer.test", source_role="third_party",
        document_sha256=digest, document_path="pages/product.json", excerpt=attention.excerpt,
        structured_provenance=attention.provenance,
    )
    if mutate_context:
        context = mutate_context(context)
    raw_model_json = "{\"judgments\":[]}"
    if quote is not None:
        raw_model_json = json.dumps({"judgments": [{
            "candidate_id": "acme-x1", "axis": axis, "stance": "support", "quote": quote,
            "document_sha256": digest,
            "claim_type": "customer_pain" if axis == "Pain" else "purchase_or_adoption",
            "applicability": "customer_task" if axis == "Pain" else "product_model",
            "direct_experience": True,
        }]})
    proposal = {
        "context_id": context.context_id, "source_sha256": digest, "model": "luna", "prompt_sha256": "a" * 64,
        "transport_error_category": None, "raw_model_json": raw_model_json,
    }
    return tmp_path, (context,), {"acme-x1": entity}, (proposal,)


@pytest.mark.parametrize("payload", [
    {"@type": "Product", "name": "Acme X1", "aggregateRating": {"ratingValue": 4, "reviewCount": 61}},
    {"props": {"product": {"name": "Acme X1", "ratingCount": 61, "rating": 4}}},
])
def test_structured_attention_is_adjudicated_without_luna_and_replays_identically(tmp_path, payload) -> None:
    run, contexts, entities, proposals = _structured_attention_fixture(tmp_path, payload)
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")

    assert replay[0]["status"] == "accepted"
    assert replay[0]["model"] == "deterministic-structured-evidence-v2"
    assert replay[0]["judgments"][0]["quote"] == contexts[0].excerpt
    assert replay[0]["judgments"][0]["document_sha256"] == contexts[0].document_sha256
    assert report["seeds"][0]["axes"]["Attention"]["score"] == 33.33


@pytest.mark.parametrize("payload", [
    {"name": "Acme X1", "reviewCount": 0},
    {"name": "Acme X1", "reviewCount": "NaN"},
    {"name": "Acme X1", "ratingValue": 4},
    {"carousel": [{"name": "Acme X1", "reviewCount": 2}]},
    {"recommendations": [{"name": "Acme X1", "reviewCount": 2}]},
    {"name": "Other X1", "reviewCount": 2},
    {"products": [{"name": "Acme X1", "reviewCount": 2}, {"name": "Acme X1", "reviewCount": 3}]},
])
def test_invalid_structured_objects_produce_no_attention_context(tmp_path, payload) -> None:
    text = json.dumps(payload)
    entity = {"identity_groups": [["acme"], ["x1"]]}
    assert not extract_structured_evidence(text, entity, source_url="https://retailer.test/p", document_sha256="a" * 64)


@pytest.mark.parametrize("mutation", [
    lambda context: StoredEvidenceContext(
        **(asdict(context) | {"excerpt": '{"product":"Acme X1","review_count":0}'})
    ),
    lambda context: StoredEvidenceContext(**(asdict(context) | {"document_sha256": "b" * 64})),
    lambda context: StoredEvidenceContext(**(asdict(context) | {"structured_provenance": {}})),
    lambda context: StoredEvidenceContext(
        **(asdict(context) | {"structured_provenance": context.structured_provenance | {"json_path": "payload[99]"}})
    ),
])
def test_structured_attention_tampering_fails_closed_in_replay_and_report(tmp_path, mutation) -> None:
    run, contexts, entities, proposals = _structured_attention_fixture(
        tmp_path, {"name": "Acme X1", "reviewCount": 61}, mutate_context=mutation
    )
    proposals = ({**proposals[0], "source_sha256": contexts[0].document_sha256},)
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")
    assert replay[0]["status"] == "rejected"
    assert report["seeds"][0]["verified_judgments"] == []


@pytest.mark.parametrize(("axis", "payload", "score"), [
    ("Product", {"@type": "Product", "name": "Acme X1", "offers": {"availability": "InStock"}}, 33.33),
    ("Technology", {"@type": "Product", "name": "Acme X1", "features": "22000Pa suction"}, 33.33),
])
def test_structured_product_and_technology_are_adjudicated_without_luna(tmp_path, axis, payload, score) -> None:
    run, contexts, entities, proposals = _structured_axis_fixture(tmp_path, payload, axis)
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")

    assert replay[0]["status"] == "accepted"
    assert replay[0]["model"] == "deterministic-structured-evidence-v2"
    assert replay[0]["judgments"][0]["axis"] == axis
    assert report["seeds"][0]["axes"][axis]["score"] == score


@pytest.mark.parametrize(("axis", "payload"), [
    ("Product", {"@type": "Product", "name": "Acme X1", "offers": {"availability": ""}}),
    ("Technology", {"@type": "Product", "name": "Acme X1", "features": "   "}),
])
def test_empty_structured_product_and_technology_values_are_not_evidence(tmp_path, axis, payload) -> None:
    text = json.dumps(payload)
    entity = {"identity_groups": [["acme"], ["x1"]]}
    records = extract_structured_evidence(
        text, entity, source_url="https://retailer.test/p", document_sha256="a" * 64
    )

    assert [item for item in records if item.axis == axis] == []


@pytest.mark.parametrize("axis", ["Product", "Technology"])
def test_structured_product_and_technology_tampering_fails_closed(tmp_path, axis) -> None:
    payload = {"@type": "Product", "name": "Acme X1", "offers": {"availability": "InStock"}, "features": "22000Pa"}
    run, contexts, entities, proposals = _structured_axis_fixture(
        tmp_path,
        payload,
        axis,
        mutate_context=lambda context: StoredEvidenceContext(
            **(asdict(context) | {"structured_provenance": context.structured_provenance | {"json_path": "x[9]"}})
        ),
    )
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")

    assert replay[0]["status"] == "rejected"
    assert report["seeds"][0]["verified_judgments"] == []


@pytest.mark.parametrize(("axis", "quote"), [
    ("Pain", "However, the only real drawbacks are its height and a very noisy cleaning cycle."),
    ("Commitment", "For the last month, I have been using it every single day in my apartment."),
])
def test_verified_review_binding_admits_identity_less_customer_quotes(tmp_path, axis, quote) -> None:
    body = (
        "For the last month, I have been using it every single day in my apartment. "
        "However, the only real drawbacks are its height and a very noisy cleaning cycle."
    )
    payload = {"@type": "Product", "name": "Acme X1", "review": [{"@type": "Review", "reviewBody": body}]}
    run, contexts, entities, proposals = _structured_axis_fixture(tmp_path, payload, axis, quote=quote)
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")

    assert replay[0]["status"] == "accepted"
    assert replay[0]["model"] != "deterministic-structured-evidence-v2"
    assert report["seeds"][0]["axes"][axis]["score"] is not None


@pytest.mark.parametrize("quote", [
    "The Acme X1 costs 1199.99 dollars and ships free.",
    "This sentence never appears inside the verified review body at all.",
])
def test_review_binding_rejects_nonreview_and_price_quotes(tmp_path, quote) -> None:
    body = "I bought it last spring and still use it weekly."
    payload = {"@type": "Product", "name": "Acme X1", "review": [{"@type": "Review", "reviewBody": body}]}
    run, contexts, entities, proposals = _structured_axis_fixture(tmp_path, payload, "Commitment", quote=quote)
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")

    assert replay[0]["status"] != "accepted"


def test_tampered_review_provenance_is_not_identity_bound(tmp_path) -> None:
    body = "For the last month, I have been using it every single day in my apartment."
    payload = {"@type": "Product", "name": "Acme X1", "review": [{"@type": "Review", "reviewBody": body}]}
    run, contexts, entities, proposals = _structured_axis_fixture(
        tmp_path,
        payload,
        "Commitment",
        quote=body,
        mutate_context=lambda context: StoredEvidenceContext(
            **(asdict(context) | {"structured_provenance": context.structured_provenance | {"json_path": "x[9]"}})
        ),
    )
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    report = build_issue_31_report(run, contexts, replay, policy="strict-v2")

    assert replay[0]["status"] != "accepted"
    assert report["seeds"][0]["verified_judgments"] == []


@pytest.mark.parametrize("brand,model,count", [
    ("Amazon Echo", "Show 8", 61), ("Dyson", "Spot+Scrub", 12), ("Roborock", "Saros Z70", 8),
    ("Shark", "HV302 Rocket Pet", 3), ("Instant Pot", "Duo", 9),
])
def test_five_retailer_style_structured_records_are_general_candidate_bound(brand, model, count) -> None:
    entity = {"identity_groups": [[brand], [model]]}
    text = json.dumps({"name": f"{brand} {model}", "reviewCount": count, "ratingValue": 4.0})
    records = extract_structured_evidence(
        text, entity, source_url="https://example.test/product", document_sha256="a" * 64
    )
    attention = next(item for item in records if item.axis == "Attention")
    assert json.loads(attention.excerpt)["review_count"] == float(count)


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
@pytest.mark.parametrize(
    ("quote", "accepted"),
    [
        ("The Dyson V15 launch is trending with strong consumer interest.", True),
        ("The Dyson V15 received 2,000 reviews.", True),
        ("Dyson V15 navigation menu has 2,000 reviews.", False),
    ],
)
def test_additive_attention_policies_preserve_legacy_and_admit_only_candidate_bound_facts(
    tmp_path, policy: str, quote: str, accepted: bool
) -> None:
    run, contexts, entities, proposals = _attention_replay_fixture(tmp_path, quote)

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)

    assert _policy_semantics("Attention", "support", quote, document_text=quote, policy=policy) is accepted
    assert (replay[0]["status"] == "accepted") is accepted
    assert report["summary"]["accepted_judgments"] == int(accepted)
    assert report["seeds"][0]["axes"]["Attention"]["score"] == (33.33 if accepted else None)


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
@pytest.mark.parametrize(
    ("quote", "accepted"),
    [
        ("Philips Hue has 0 reviews.", False),
        ("Philips Hue has 0.0 comments.", False),
        ("Philips Hue has 1 review.", True),
        ("Philips Hue has 1,234 views.", True),
        ("Philips Hue 리뷰 0건", False),
        ("Philips Hue 리뷰 1건", True),
        ("Philips Hue has 0% recommendation.", False),
        ("Philips Hue has 82% recommendation.", True),
        ("Philips Hue has 1,2 reviews.", False),
        ("Philips Hue navigation menu has 1,234 reviews.", False),
        ("Navigation has 1,234 reviews.", False),
    ],
)
def test_additive_attention_policies_require_positive_candidate_bound_quantities(
    tmp_path, policy: str, quote: str, accepted: bool
) -> None:
    run, contexts, entities, proposals = _attention_replay_fixture(
        tmp_path,
        quote,
        candidate_id="philips-hue",
        title="Philips Hue",
        identity_groups=[["philips"], ["hue"]],
    )

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)

    assert _policy_semantics("Attention", "support", quote, document_text=quote, policy=policy) is accepted
    assert (replay[0]["status"] == "accepted") is accepted


@pytest.mark.parametrize("policy", sorted(POLICIES))
def test_policy_fixture_rejects_zero_attention_as_hard_guard(policy: str) -> None:
    case = {
        "name": "zero_reviews_never_support_attention",
        "document": "Philips Hue 리뷰 0건",
        "identity_groups": [["philips"], ["hue"]],
        "axis": "Attention",
        "stance": "support",
        "quote": "Philips Hue 리뷰 0건",
        "proposal_source": "model",
        "source_role": "third_party",
        "expected": "reject",
        "hard_guard_negative": True,
    }

    metrics = evaluate_policy_fixture_cases([case], policy)

    assert metrics["fp"] == 0
    assert metrics["hard_guard_failures"] == []
    assert metrics["eligible_for_selection"] is True


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
def test_additive_attention_policies_accept_exact_dyson_rating_quote_from_targeted_run(tmp_path, policy: str) -> None:
    quote = "Dyson 360 Vis Nav™\n\n1090 Ratings\n\n3.4 stars out of 5 from 1090 Ratings"
    run, contexts, entities, proposals = _attention_replay_fixture(
        tmp_path,
        quote,
        candidate_id="dyson-360-vis-nav",
        title="Dyson 360 Vis Nav",
        identity_groups=[["dyson"], ["360", "vis", "nav"]],
    )

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)

    assert replay[0]["status"] == "accepted"
    assert replay[0]["judgments"][0]["quote"] == quote
    assert report["seeds"][0]["axes"]["Attention"]["score"] == 33.33


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
def test_additive_attention_policies_fallback_to_exact_multiline_dyson_rating_span(tmp_path, policy: str) -> None:
    document = """Dyson 360 Vis Nav™

1090 Ratings

3.4 stars out of 5 from 1090 Ratings

Explore Dyson robot vacuums"""
    quote = "Dyson 360 Vis Nav™\n\n1090 Ratings\n\n3.4 stars out of 5 from 1090 Ratings"
    run, contexts, entities, proposals = _attention_replay_fixture(
        tmp_path,
        "",
        candidate_id="dyson-360-vis-nav",
        title="Dyson 360 Vis Nav",
        identity_groups=[["dyson"], ["360", "vis", "nav"]],
        document_text=document,
        raw_model_json='{"judgments":[]}',
    )

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)

    assert replay[0]["status"] == "accepted"
    assert replay[0]["judgments"][0]["quote"] == quote
    assert report["seeds"][0]["axes"]["Attention"]["score"] == 33.33
    assert report["seeds"][0]["customer_evidence_score"]["status"] == "ASSESSED"


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
@pytest.mark.parametrize(
    ("candidate_id", "title", "identity_groups", "document"),
    [
        ("dyson-360-vis-nav", "Dyson 360 Vis Nav", [["dyson"], ["360", "vis", "nav"]],
         "Dyson 360 Vis Nav™\n\nNavigation\n\n1090 Ratings"),
        ("shark-wandvac", "Shark WANDVAC", [["shark"], ["wandvac"]],
         "Shark WANDVAC\n\nI would recommend this to a friend\n\n1090 Ratings"),
    ],
)
def test_additive_attention_fallback_rejects_unbound_numeric_and_recommendation_spans(
    tmp_path, policy: str, candidate_id: str, title: str, identity_groups: list[list[str]], document: str
) -> None:
    run, contexts, entities, proposals = _attention_replay_fixture(
        tmp_path, "", candidate_id=candidate_id, title=title, identity_groups=identity_groups,
        document_text=document, raw_model_json='{"judgments":[]}',
    )

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)

    assert replay[0]["status"] != "accepted"
    assert report["seeds"][0]["axes"]["Attention"]["score"] is None


@pytest.mark.parametrize("policy", ("attention-signal-v2", "broad-evidence-v2"))
def test_additive_attention_policies_reject_unbound_shark_recommendation(tmp_path, policy: str) -> None:
    quote = "I would recommend this to a friend"
    run, contexts, entities, proposals = _attention_replay_fixture(
        tmp_path,
        quote,
        candidate_id="shark-wandvac",
        title="Shark WANDVAC",
        identity_groups=[["shark"], ["wandvac"]],
    )

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)

    assert replay[0]["status"] != "accepted"
    assert replay[0]["judgments"] == []
    assert report["seeds"][0]["axes"]["Attention"]["score"] is None


@pytest.mark.parametrize("policy", sorted(POLICIES))
def test_report_keeps_every_replay_judgment_accepted_by_its_policy_semantic_gate(tmp_path, policy: str) -> None:
    quote = "The Dyson V15 launch is trending with strong consumer interest."
    run, contexts, entities, proposals = _attention_replay_fixture(tmp_path, quote)

    replay = replay_paired_proposals(run, contexts, entities, proposals, policy=policy)
    report = build_issue_31_report(run, contexts, replay, policy=policy)
    replay_accepted = [
        judgment
        for result in replay
        for judgment in result["judgments"]
        if _policy_semantics(
            judgment["axis"], judgment["stance"], judgment["quote"], document_text=quote, policy=policy
        )
    ]

    assert len(report["seeds"][0]["verified_judgments"]) == len(replay_accepted)
    assert report["summary"]["accepted_judgments"] == len(replay_accepted)


def test_paired_capture_parallel_resume_is_ordered_and_calls_only_missing_contexts(tmp_path) -> None:
    contexts = tuple(
        StoredEvidenceContext(
            context_id=f"paired-{index}",
            candidate_id="aster",
            title="Aster",
            axis="Technology",
            intent="support",
            document_path=f"pages/aster-{index}.json",
            url=f"https://example.test/aster-{index}",
            source_group="example.test",
            source_role="third_party",
            document_sha256=f"{index:064x}",
            excerpt=f"Aster evidence {index}.",
        )
        for index in range(6)
    )

    class Model:
        last_model = "luna"

        def __init__(self) -> None:
            self.calls: list[str] = []

        def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
            del schema
            self.calls.append(prompt)
            return '{"judgments":[]}'

    checkpoints = tmp_path / "checkpoints"
    model = Model()
    proposals = capture_paired_proposals(
        contexts, model, provider="opencodex", model_name="luna", checkpoint_dir=checkpoints, workers=3
    )
    assert len(model.calls) == len(contexts)
    assert [proposal["context_id"] for proposal in proposals] == [context.context_id for context in contexts]
    resumed_model = Model()
    resumed = capture_paired_proposals(
        contexts, resumed_model, provider="opencodex", model_name="luna", checkpoint_dir=checkpoints, workers=1
    )
    assert resumed_model.calls == []
    assert resumed == proposals
    (checkpoints / f"{contexts[2].context_id}.json").unlink()
    partial_model = Model()
    capture_paired_proposals(
        contexts, partial_model, provider="opencodex", model_name="luna", checkpoint_dir=checkpoints, workers=2
    )
    assert len(partial_model.calls) == 1


def test_paired_capture_seeds_unchanged_contexts_and_calls_only_new_contexts(tmp_path) -> None:
    contexts = tuple(
        StoredEvidenceContext(
            context_id=f"paired-{index}", candidate_id="aster", title="Aster", axis="Technology",
            intent="support", document_path=f"pages/{index}.json", url=f"https://example.test/{index}",
            source_group="example.test", source_role="third_party", document_sha256=f"{index:064x}",
            excerpt=f"Aster evidence {index}.",
        )
        for index in range(1116)
    )
    seed_contexts = contexts[:1110]

    class Model:
        last_model = "luna"

        def __init__(self) -> None:
            self.calls = 0

        def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
            del prompt, schema
            self.calls += 1
            return '{"judgments":[]}'

    seed = capture_paired_proposals(seed_contexts, Model(), provider="opencodex", model_name="luna")
    artifact = {
        "schema": "palgam_ai.issue_31_paired_proposals.v1",
        "proposal_count": len(seed),
        "proposal_run_sha256": hashlib.sha256(
            json.dumps(seed, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "proposals": seed,
    }
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    _, reused = _seed_proposals(
        path, contexts, provider="opencodex", model_name="luna", checkpoint_dir=tmp_path / "checkpoints"
    )
    model = Model()
    proposals = capture_paired_proposals(
        contexts, model, provider="opencodex", model_name="luna", checkpoint_dir=tmp_path / "checkpoints"
    )
    assert reused == 1110
    assert model.calls == 6
    assert [proposal["context_id"] for proposal in proposals] == [context.context_id for context in contexts]


@pytest.mark.parametrize("change", ("source", "prompt", "provider", "model"))
def test_seeded_capture_does_not_reuse_changed_identity(tmp_path, change: str) -> None:
    context = StoredEvidenceContext(
        context_id="paired", candidate_id="aster", title="Aster", axis="Technology", intent="support",
        document_path="pages/aster.json", url="https://example.test/aster", source_group="example.test",
        source_role="third_party", document_sha256="a" * 64, excerpt="Aster evidence.",
    )
    proposal = capture_paired_proposals((context,), EmptyModel(), provider="opencodex", model_name="luna")[0]
    if change == "source":
        proposal["source_sha256"] = "b" * 64
    elif change == "prompt":
        proposal["prompt_sha256"] = "b" * 64
    elif change == "provider":
        proposal["provider"] = "openrouter"
    else:
        proposal["model"] = "other"
    artifact = {"schema": "palgam_ai.issue_31_paired_proposals.v1", "proposal_count": 1, "proposals": [proposal]}
    artifact["proposal_run_sha256"] = hashlib.sha256(
        json.dumps(artifact["proposals"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(artifact), encoding="utf-8")
    _, reused = _seed_proposals(
        path, (context,), provider="opencodex", model_name="luna", checkpoint_dir=tmp_path / "checkpoints"
    )
    assert reused == 0


def test_seeded_capture_rejects_malformed_artifact(tmp_path) -> None:
    path = tmp_path / "seed.json"
    proposals = [{}]
    path.write_text(json.dumps({
        "schema": "palgam_ai.issue_31_paired_proposals.v1", "proposal_count": 1, "proposals": proposals,
        "proposal_run_sha256": hashlib.sha256(
            json.dumps(proposals, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="malformed"):
        _seed_proposals(path, (), provider="opencodex", model_name="luna", checkpoint_dir=tmp_path / "checkpoints")


def test_paired_capture_rejects_checkpoint_identity_mismatch(tmp_path) -> None:
    context = StoredEvidenceContext(
        context_id="paired", candidate_id="aster", title="Aster", axis="Technology", intent="support",
        document_path="pages/aster.json", url="https://example.test/aster", source_group="example.test",
        source_role="third_party", document_sha256="a" * 64, excerpt="Aster evidence."
    )
    checkpoint = tmp_path / "checkpoints"
    checkpoint.mkdir()
    (checkpoint / "paired.json").write_text(
        json.dumps({"context_id": "paired", "source_sha256": "wrong"}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="checkpoint identity mismatch"):
        capture_paired_proposals(
            (context,), EmptyModel(), provider="opencodex", model_name="luna", checkpoint_dir=checkpoint
        )


def test_paired_runner_create_resume_output_lifecycle_is_exclusive(tmp_path) -> None:
    output = tmp_path / "paired"
    _validate_output_root("create", output)
    with pytest.raises(FileNotFoundError, match="resume mode"):
        _validate_output_root("resume", output)
    output.mkdir()
    with pytest.raises(FileExistsError, match="create mode"):
        _validate_output_root("create", output)
    _validate_output_root("resume", output)


def test_weak_signal_scoring_is_non_null_only_for_weak_support() -> None:
    from palgam_ai.application.analysis.adjudicate_stored_evidence import _axis_report

    weak = {
        "axis": "Product",
        "stance": "support",
        "source_role": "interested",
        "source_group": "seller.example",
        "disclosure": "disclosed_sponsored",
    }
    counter = {**weak, "stance": "counter"}
    assert _axis_report("Product", [weak], [], score_100=None, weak_signal=True)["score"] == 16.67
    assert _axis_report("Product", [counter], [], score_100=None, weak_signal=True)["score"] is None
    assert _axis_report("Product", [counter], [], score_100=None, counter_zero=True, weak_signal=True)["score"] == 0


class FixtureModel:
    last_model = "fixture-model"

    def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
        assert "<source_excerpt>" in prompt
        assert schema["required"] == ["judgments"]
        document_sha256 = prompt.split("document_sha256=", 1)[1].split(".", 1)[0]
        return json.dumps(
            {
                "judgments": [
                    {
                        "candidate_id": "roborock-saros-z70",
                        "axis": "Pain",
                        "stance": "support",
                        "quote": "두꺼운 러그에서 자주 멈춰 청소가 불편했습니다.",
                        "document_sha256": document_sha256,
                        "claim_type": "customer_pain",
                        "applicability": "customer_task",
                        "direct_experience": False,
                    }
                ]
            },
            ensure_ascii=False,
        )


class EmptyModel:
    last_model = "empty-model"

    def propose(self, *, prompt: str, schema: dict[str, object]) -> str:
        del prompt, schema
        return '{"judgments":[]}'


def test_bounded_context_requires_all_identity_groups() -> None:
    text = "무관한 청소기입니다.\n로보락 사로스 Z70 사용기\n두꺼운 러그에서 불편했습니다."

    context = bounded_identity_context(text, [["로보락"], ["z70", "사로스"]])

    assert "로보락 사로스 Z70" in context
    assert "불편했습니다" in context


def test_stored_contexts_derive_manifest_from_append_only_pages(tmp_path) -> None:
    run = tmp_path / "run"
    pages = run / "pages"
    pages.mkdir(parents=True)
    text = "Aster Safe Knob controls a stove. The automatic shutoff prevents unattended cooking."
    entity = {
        "id": "aster-safe-knob",
        "title": "Aster Safe Knob",
        "category": "cooking_safety",
        "identity_level": "product",
        "scoring_eligible": True,
        "exclusion_reason": None,
        "identity_groups": [["aster"], ["knob", "stove"]],
        "quote_groups": [["aster"], ["knob"]],
    }
    (run / "entities.json").write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    (pages / "aster.json").write_text(
        json.dumps(
            {
                "entity": entity["id"],
                "axis": "Technology",
                "intent": "support",
                "kind": "original",
                "url": "https://review.example/aster",
                "source_group": "review.example",
                "status": "collected",
                "relevance": "relevant",
                "text": text,
                "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            }
        ),
        encoding="utf-8",
    )

    contexts = load_stored_contexts(run)

    assert {(item.axis, item.url) for item in contexts} == {
        ("Pain", "https://review.example/aster"),
        ("Technology", "https://review.example/aster"),
    }


def test_immutable_rerun_selects_seven_subset_from_source_superset_and_resumes(tmp_path) -> None:
    source = tmp_path / "source"
    pages = source / "pages"
    pages.mkdir(parents=True)
    entities = []
    related_seeds = []
    source_candidate_ids = tuple(candidate_id.replace("-", " ") for candidate_id in SEVEN_CANDIDATE_IDS)
    for candidate_id in (*source_candidate_ids, *(f"extra-{index}" for index in range(29))):
        entity = {
            "id": candidate_id,
            "title": candidate_id,
            "identity_level": "product",
            "scoring_eligible": True,
            "exclusion_reason": None,
            "identity_groups": [[candidate_id]],
            "quote_groups": [[candidate_id]],
        }
        text = f"{candidate_id} is available."
        (pages / f"{candidate_id}.json").write_text(
            json.dumps(
                {
                    "entity": candidate_id,
                    "axis": "Product",
                    "intent": "support",
                    "kind": "original",
                    "url": f"https://example.test/{candidate_id}",
                    "source_group": "example.test",
                    "status": "collected",
                    "relevance": "relevant",
                    "text": text,
                    "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                }
            ),
            encoding="utf-8",
        )
        entities.append(entity)
        related_seeds.append(
            {
                "candidate_id": candidate_id,
                "title": candidate_id,
                "related_originals": [
                    {
                        "url": f"https://example.test/{candidate_id}",
                        "source_group": "example.test",
                        "axis": "Product",
                        "intent": "support",
                        "source_role": "third_party",
                        "judgment_eligible": True,
                    }
                ],
            }
        )
    (source / "entities.json").write_text(json.dumps({"entities": entities}), encoding="utf-8")
    (source / "related-original-urls-by-seed.json").write_text(
        json.dumps({"total_related_originals": len(related_seeds), "seeds": related_seeds}), encoding="utf-8"
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"schema": "fixture", "candidate_ids": list(SEVEN_CANDIDATE_IDS)}), encoding="utf-8"
    )
    output = tmp_path / "output"
    source_before = {path.relative_to(source): path.read_bytes() for path in source.rglob("*") if path.is_file()}

    metadata, contexts = prepare_run(
        mode="create",
        source_run=source,
        output_run=output,
        candidate_manifest=manifest,
        provider="opencodex",
        model="fixture",
        run_version="v1",
    )

    assert output.joinpath(METADATA_NAME).is_file()
    assert {context.candidate_id for context in contexts} == set(source_candidate_ids)
    assert len(entities) == 36
    assert metadata["candidate_manifest"]["candidate_ids"] == list(SEVEN_CANDIDATE_IDS)
    assert source_before == {
        path.relative_to(source): path.read_bytes() for path in source.rglob("*") if path.is_file()
    }
    prepare_run(
        mode="resume",
        source_run=source,
        output_run=output,
        candidate_manifest=manifest,
        provider="opencodex",
        model="fixture",
        run_version="v1",
    )
    with pytest.raises(FileExistsError):
        prepare_run(
            mode="create",
            source_run=source,
            output_run=output,
            candidate_manifest=manifest,
            provider="opencodex",
            model="fixture",
            run_version="v1",
        )
    with pytest.raises(ValueError):
        prepare_run(
            mode="resume",
            source_run=source,
            output_run=output,
            candidate_manifest=manifest,
            provider="opencodex",
            model="other",
            run_version="v1",
        )
    manifest.write_text(json.dumps({"candidate_ids": list(SEVEN_CANDIDATE_IDS[:-1])}), encoding="utf-8")
    with pytest.raises(ValueError, match="resume metadata"):
        prepare_run(
            mode="resume",
            source_run=source,
            output_run=output,
            candidate_manifest=manifest,
            provider="opencodex",
            model="fixture",
            run_version="v1",
        )


def test_full_source_manifest_accepts_zero_context_candidates_and_reports_unassessed(tmp_path) -> None:
    source = tmp_path / "source"
    pages = source / "pages"
    pages.mkdir(parents=True)
    entities = []
    related_seeds = []
    source_candidate_ids = [f"candidate-{index}" for index in range(36)]
    for index, candidate_id in enumerate(source_candidate_ids):
        entity = {
            "id": candidate_id,
            "title": candidate_id,
            "identity_level": "product",
            "scoring_eligible": True,
            "exclusion_reason": None,
            "identity_groups": [[candidate_id]],
            "quote_groups": [[candidate_id]],
        }
        entities.append(entity)
        originals = []
        if index == 0:
            related_seeds.append({"candidate_id": candidate_id, "title": candidate_id, "related_originals": originals})
            continue
        text = f"{candidate_id} is available."
        (pages / f"{candidate_id}.json").write_text(
            json.dumps({
                "entity": candidate_id, "axis": "Product", "intent": "support", "kind": "original",
                "url": f"https://example.test/{candidate_id}", "source_group": "example.test",
                "status": "collected", "relevance": "relevant", "text": text,
                "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            }),
            encoding="utf-8",
        )
        originals.append({
            "url": f"https://example.test/{candidate_id}", "source_group": "example.test",
            "axis": "Product", "intent": "support", "source_role": "third_party", "judgment_eligible": True,
        })
        related_seeds.append({"candidate_id": candidate_id, "title": candidate_id, "related_originals": originals})
    (source / "entities.json").write_text(json.dumps({"entities": entities}), encoding="utf-8")
    (source / "related-original-urls-by-seed.json").write_text(
        json.dumps({"total_related_originals": 0, "seeds": related_seeds}), encoding="utf-8"
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"candidate_ids": list(reversed(source_candidate_ids))}), encoding="utf-8")

    metadata, contexts = prepare_run(
        mode="create", source_run=source, output_run=tmp_path / "output", candidate_manifest=manifest,
        provider="opencodex", model="fixture", run_version="v1",
    )

    assert metadata["candidate_manifest"]["candidate_ids"] == sorted(source_candidate_ids)
    assert len(contexts) == 70
    report = build_issue_31_report(source, contexts, (), candidate_ids=metadata["candidate_manifest"]["candidate_ids"])
    zero_context = next(seed for seed in report["seeds"] if seed["candidate_id"] == "candidate-0")
    assert len(report["seeds"]) == 36
    assert zero_context["judgment_context_count"] == 0
    assert zero_context["customer_evidence_score"]["status"] == "UNASSESSED"


@pytest.mark.parametrize(
    ("candidate_ids", "message"),
    [([], "at least one"), (["bad_slug"], "canonical slugs"), (["Known", "known"], "duplicate")],
)
def test_manifest_rejects_empty_noncanonical_and_normalized_duplicate_ids(tmp_path, candidate_ids, message) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"candidate_ids": candidate_ids}), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_candidate_manifest(manifest)


def test_manifest_accepts_meaningful_plus_in_canonical_product_id(tmp_path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"candidate_ids": ["dyson-spot+scrub"]}), encoding="utf-8")

    assert load_candidate_manifest(manifest)["candidate_ids"] == ["dyson-spot+scrub"]


def test_manifest_rejects_unknown_and_ineligible_before_creating_output(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "entities.json").write_text(json.dumps({"entities": [{
        "id": "ineligible", "title": "Ineligible", "scoring_eligible": False,
    }]}), encoding="utf-8")
    for candidate_id, message in (("unknown", "exactly one"), ("ineligible", "scoring-eligible")):
        manifest = tmp_path / f"{candidate_id}.json"
        output = tmp_path / f"{candidate_id}-output"
        manifest.write_text(json.dumps({"candidate_ids": [candidate_id]}), encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            prepare_run(
                mode="create", source_run=source, output_run=output, candidate_manifest=manifest,
                provider="opencodex", model="fixture", run_version="v1",
            )
        assert not output.exists()


def test_immutable_rerun_rejects_duplicate_manifest_ids(tmp_path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"candidate_ids": [*SEVEN_CANDIDATE_IDS[:-1], SEVEN_CANDIDATE_IDS[0]]}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate"):
        from run_issue_31_openrouter_batch import load_candidate_manifest

        load_candidate_manifest(manifest)


def test_stored_run_adjudicates_scores_and_resumes_from_checkpoints(tmp_path) -> None:
    run = tmp_path / "run"
    pages = run / "pages"
    pages.mkdir(parents=True)
    text = "로보락 사로스 Z70 사용기\n두꺼운 러그에서 자주 멈춰 청소가 불편했습니다."
    digest = hashlib.sha256(text.encode()).hexdigest()
    entity = {
        "id": "roborock-saros-z70",
        "title": "Roborock Saros Z70",
        "category": "robot_vacuum",
        "household_tasks": ["청소"],
        "division": "LIVING_SOLUTION",
        "identity_level": "product",
        "scoring_eligible": True,
        "exclusion_reason": None,
        "quote_groups": [["로보락", "roborock"], ["z70", "사로스"]],
    }
    (run / "entities.json").write_text(json.dumps({"entities": [entity]}), encoding="utf-8")
    related = {
        "schema": "fixture",
        "total_related_originals": 1,
        "seeds": [
            {
                "candidate_id": entity["id"],
                "title": entity["title"],
                "related_originals": [
                    {
                        "url": "https://review.example/z70",
                        "source_group": "review.example",
                        "axis": "Pain",
                        "intent": "support",
                        "source_role": "third_party",
                        "judgment_eligible": True,
                    }
                ],
            }
        ],
    }
    (run / "related-original-urls-by-seed.json").write_text(json.dumps(related), encoding="utf-8")
    (pages / "z70.json").write_text(
        json.dumps(
            {
                "entity": entity["id"],
                "axis": "Pain",
                "intent": "support",
                "kind": "original",
                "url": "https://review.example/z70",
                "status": "collected",
                "relevance": "relevant",
                "text": text,
                "text_sha256": digest,
            }
        ),
        encoding="utf-8",
    )

    contexts = load_stored_contexts(run)
    results = adjudicate_stored_contexts(
        run, contexts, {entity["id"]: entity}, FixtureModel(), checkpoint_namespace="fixture"
    )
    original_before = (pages / "z70.json").read_bytes()
    checkpoint_path = run / "issue-31-llm-checkpoints" / "fixture" / f"{contexts[0].context_id}.json"
    checkpoint_before = checkpoint_path.read_bytes()
    resumed = adjudicate_stored_contexts(
        run, contexts, {entity["id"]: entity}, FixtureModel(), checkpoint_namespace="fixture"
    )
    report = build_issue_31_report(run, contexts, results)
    empty = adjudicate_stored_contexts(
        run,
        contexts,
        {entity["id"]: entity},
        EmptyModel(),
        checkpoint_namespace="empty-model",
        allow_deterministic_fallback=False,
    )

    assert results == resumed
    assert checkpoint_path.read_bytes() == checkpoint_before
    assert (pages / "z70.json").read_bytes() == original_before
    assert results[0]["status"] == "accepted"
    assert json.loads(checkpoint_before)["normalized_model_fields"] == []
    assert report["summary"]["accepted_judgments"] == 1
    assert report["seeds"][0]["customer_evidence_score"]["coverage"] == 0.4
    assert report["seeds"][0]["customer_evidence_score"]["assessed_axes"] == 1
    assert report["seeds"][0]["customer_evidence_score"]["score"] is None
    assert report["seeds"][0]["customer_evidence_score"]["formula_version"] == "detail-e5-mean-v1"
    provisional = report["seeds"][0]["provisional_customer_evidence_score"]
    assert provisional["score"] == report["seeds"][0]["axes"]["Pain"]["score"]
    assert provisional["status"] == "UNCONFIRMED"
    assert provisional["missing_axes"] == ["Attention", "Product", "Technology", "Commitment"]
    assert report["seeds"][0]["final_customer_evidence_score"] == provisional
    assert report["seeds"][0]["axes"]["Pain"]["score"] is not None
    assert report["seeds"][0]["axes"]["Attention"]["score"] is None
    assert empty[0]["status"] == "rejected"
    assert empty[0]["judgments"] == []


def test_detail_e5_requires_all_five_axis_scores_without_imputation() -> None:
    axes = {axis: {"score": score} for axis, score in zip(AXES, (0, 25, 50, 75, 100), strict=True)}

    assert detail_e5_score(axes) == 50.0
    axes["Commitment"]["score"] = None
    assert detail_e5_score(axes) is None
    axes["Commitment"] = {"score": 100}
    axes["Pain"] = {"score": None, "status": "COUNTER_ONLY"}
    assert detail_e5_score(axes) is None


@pytest.mark.parametrize(
    ("scores", "expected_score", "status", "missing"),
    [
        ((0, 25, 50, 75, 100), 50.0, "CONFIRMED", []),
        ((0, 25, 50, 75, None), 37.5, "UNCONFIRMED", ["Commitment"]),
        ((0, 25, 50, None, None), 25.0, "UNCONFIRMED", ["Technology", "Commitment"]),
        ((None, None, 50, None, None), 50.0, "UNCONFIRMED", ["Pain", "Attention", "Technology", "Commitment"]),
        ((None, None, None, None, None), None, "UNASSESSED", list(AXES)),
    ],
)
def test_provisional_detail_e5_excludes_null_axes(scores, expected_score, status, missing) -> None:
    axes = {axis: {"score": score} for axis, score in zip(AXES, scores, strict=True)}

    aggregate = provisional_detail_e5_score(axes)

    assert aggregate["score"] == expected_score
    assert aggregate["status"] == status
    assert aggregate["assessed_axes"] == 5 - len(missing)
    assert aggregate["total_axes"] == 5
    assert aggregate["coverage"] == round((5 - len(missing)) / 5, 2)
    assert aggregate["missing_axes"] == missing


def test_provisional_detail_e5_actual_seven_candidate_values() -> None:
    expected = {
        "apple-tv": ((97.92, None, 95.83, 95.83, 95.83), 96.35),
        "dyson-360-vis-nav": ((33.33, 16.67, 95.83, 97.92, 50.0), 58.75),
        "dyson-v15-detect": ((None, 50.0, 97.92, 95.83, 16.67), 65.11),
        "philips-hue": ((91.67, 50.0, 95.83, 95.83, 50.0), 76.67),
        "roborock-saros-10r": ((25.0, None, 91.67, 91.67, None), 69.45),
        "shark-wandvac": ((25.0, None, 50.0, 95.83, None), 56.94),
        "xiaomi-dust-mite-vacuum-cleaner": ((None, None, 33.33, 83.33, None), 58.33),
    }
    for candidate_id, (scores, score) in expected.items():
        axes = {axis: {"score": value} for axis, value in zip(AXES, scores, strict=True)}
        assert provisional_detail_e5_score(axes)["score"] == score, candidate_id


@pytest.mark.parametrize(
    ("scores", "expected", "status"),
    [
        ((0, 25, 50, 75, 100), 50.0, "CONFIRMED"),
        ((97.92, None, 95.83, 95.83, 95.83), 77.08, "UNCONFIRMED"),
        ((25.0, None, 91.67, 91.67, None), 41.67, "UNCONFIRMED"),
        ((None, None, 33.33, None, None), 6.67, "UNCONFIRMED"),
        ((None, None, None, None, None), None, "UNASSESSED"),
    ],
)
def test_coverage_adjusted_detail_e5_weights_missing_axes_without_imputing(scores, expected, status) -> None:
    axes = {axis: {"score": score} for axis, score in zip(AXES, scores, strict=True)}

    aggregate = coverage_adjusted_detail_e5_score(axes)

    assert aggregate["score"] == expected
    assert aggregate["status"] == status
    assert aggregate["formula_version"] == "detail-e5-coverage-adjusted-v1"
    assert aggregate["assessed_axes"] == sum(score is not None for score in scores)


def test_coverage_adjusted_score_is_additive_and_never_redefines_strict_e5(tmp_path) -> None:
    run, contexts, entities, proposals = _structured_axis_fixture(
        tmp_path, {"@type": "Product", "name": "Acme X1", "aggregateRating": {"reviewCount": 61}}, "Attention"
    )
    replay = replay_paired_proposals(run, contexts, entities, proposals, policy="strict-v2")
    seed = build_issue_31_report(run, contexts, replay, policy="strict-v2")["seeds"][0]

    assert seed["customer_evidence_score"]["score"] is None
    assert seed["provisional_customer_evidence_score"]["score"] == 33.33
    assert seed["coverage_adjusted_customer_evidence_score"]["score"] == 6.67
    assert seed["final_customer_evidence_score"]["score"] == 33.33


def test_policy_is_immutable_resume_identity(tmp_path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "entities.json").write_text(json.dumps({"entities": []}), encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"candidate_ids": list(SEVEN_CANDIDATE_IDS)}), encoding="utf-8")
    # Missing contexts is deliberately checked before metadata; use the established fixture above
    # for lifecycle coverage and verify policy appears directly in metadata construction.
    from run_issue_31_openrouter_batch import _metadata, load_candidate_manifest

    metadata = _metadata(source, load_candidate_manifest(manifest), "opencodex", "fixture", "v1", "context-v1")
    assert metadata["policy"] == "context-v1"


def test_counter_only_is_zero_only_for_counter_zero() -> None:
    from palgam_ai.application.analysis.adjudicate_stored_evidence import _axis_report

    judgment = {
        "axis": "Pain",
        "stance": "counter",
        "source_group": "x",
        "source_role": "third_party",
        "disclosure": "unknown",
    }
    assert _axis_report("Pain", [judgment], [], score_100=None)["score"] is None
    assert _axis_report("Pain", [judgment], [], score_100=None, counter_zero=True)["score"] == 0


def test_markdown_writes_the_complete_seed_table_before_details(tmp_path) -> None:
    def seed(title: str) -> dict:
        return {
            "title": title,
            "axes": {
                axis: {
                    "score": None,
                    "status": "UNASSESSED",
                    "evidence_count": 0,
                    "coverage": 0.0,
                    "support": 0,
                    "counter": 0,
                }
                for axis in AXES
            },
            "customer_evidence_score": {"coverage": 0, "assessed_axes": 0, "status": "UNASSESSED"},
            "accepted_judgment_count": 0,
            "related_original_count": 0,
            "verified_judgments": [],
            "strict_validation_failures": [],
        }

    report = {
        "summary": {
            "related_originals": 0,
            "adjudicated_contexts": 0,
            "accepted_judgments": 0,
            "assessed_seeds": 0,
        },
        "seeds": [seed("first"), seed("second")],
    }

    _, markdown_path = write_issue_31_artifacts(tmp_path, report)
    markdown = markdown_path.read_text(encoding="utf-8")
    write_issue_31_artifacts(tmp_path, report)

    assert markdown.index("| second |") < markdown.index("## first")
    changed = json.loads(json.dumps(report))
    changed["summary"]["accepted_judgments"] = 1
    with pytest.raises(FileExistsError):
        write_issue_31_artifacts(tmp_path, changed)


@pytest.mark.parametrize(
    ("axis", "stance", "quote", "expected"),
    [
        ("Pain", "support", "집에서 세척할 생각만 하면 머리가 지끈거렸습니다.", True),
        ("Pain", "support", "Traditional washing can damage the cap and cause anxiety.", True),
        ("Pain", "support", "Please read all instructions to prevent personal injury.", False),
        ("Attention", "counter", "총 11개", False),
        ("Product", "support", "오라클 머신 BES980BSS", False),
        ("Product", "support", "로봇 팔을 탑재한 사로스 Z70 출시", True),
        ("Product", "support", "오는 16일부터 매장에서 구입할 수 있습니다.", True),
        ("Product", "counter", "사전 예약 판매 혜택받고 구매하세요.", False),
        ("Technology", "counter", "바닥의 양말을 인식하지 못했습니다.", True),
        ("Technology", "support", "The system automatically monitors and controls the device.", True),
        ("Technology", "support", "이 기기는 음성과 터치 상호작용을 모두 지원하며", True),
        ("Technology", "counter", "니카사 등 몇몇 브랜드는 활용도가 아쉬웠습니다.", False),
    ],
)
def test_axis_semantics_rejects_schema_valid_but_unsupported_judgments(
    axis: str, stance: str, quote: str, expected: bool
) -> None:
    assert _passes_axis_semantics(axis, stance, quote) is expected


def test_multilingual_adjacent_unassessed_and_counter_fixture() -> None:
    payload = json.loads((FIXTURES / "issue_31_multilingual_adjudication.json").read_text(encoding="utf-8"))

    for case in payload["cases"]:
        digest = hashlib.sha256(case["document"].encode()).hexdigest()
        candidate = CandidateEntity(
            case["candidate_id"],
            case["brand"],
            case["product"],
            tuple(alias for group in case["identity_groups"] for alias in group),
            (CandidateMention("fixture", "https://fixture.invalid", case["product"], None),),
        )
        document = EvidenceDocument(
            case["name"],
            "https://fixture.invalid/source",
            case["document"],
            digest,
            SourceRole.THIRD_PARTY,
            product_model_verified=True,
            verified_claim_type=claim_type_for_axis(EvidenceAxis(case["axis"])),
        )
        raw = json.dumps(
            {
                "judgments": [
                    {
                        "candidate_id": case["candidate_id"],
                        "axis": case["axis"],
                        "stance": case["stance"],
                        "quote": case["quote"],
                        "document_sha256": digest,
                        "claim_type": claim_type_for_axis(EvidenceAxis(case["axis"])).value,
                        "applicability": "customer_task" if case["axis"] == "Pain" else "product_model",
                        "direct_experience": False,
                    }
                ]
            }
        )
        validated = validate_proposals(raw, candidate, document, identity_groups=case["identity_groups"])
        semantic = bool(validated.accepted) and _passes_axis_semantics(
            case["axis"], case["stance"], case["quote"], document_text=case["document"]
        )

        assert semantic is (case["expected"] == "accepted"), case["name"]


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("I plan to buy this after the trial.", CommitmentSignal.PURCHASE_INTENT),
        ("I bought it and used it every week.", CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE),
        ("Pre-orders reached 2,000 units.", CommitmentSignal.TRANSACTION_PROXY),
        ("Verified purchase with an order receipt.", CommitmentSignal.VERIFIED_TRANSACTION),
        ("The listed price is $129.", None),
        ("Search volume rose by 30 percent.", None),
    ],
)
def test_commitment_signal_classes_exclude_price_and_search_volume(
    quote: str, expected: CommitmentSignal | None
) -> None:
    assert classify_commitment_signal(quote) is expected


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("I've used the Dyson V15 for two years.", CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE),
        ("We own a Dyson V15.", CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE),
        ("This is my second WandVac; I purchased it again.", CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE),
        ("Saros 10R is available now.", None),
        ("and now the Saros 10R", None),
        ("가격은 $999입니다.", None),
    ],
)
def test_commitment_explicit_grammar_remains_noninferential(quote: str, expected: CommitmentSignal | None) -> None:
    assert classify_commitment_signal(quote) is expected


def test_normalization_records_server_owned_changes_and_malformed_proposals_fail_closed() -> None:
    from palgam_ai.application.analysis.adjudicate_stored_evidence import StoredEvidenceContext

    context = StoredEvidenceContext(
        "context",
        "dyson-v15-detect",
        "Dyson V15",
        "Pain",
        "support",
        "https://example.test",
        "example.test",
        "third_party",
        "expected-hash",
        "pages/v15.json",
        "Dyson V15 is pretty heavy.",
    )
    raw = json.dumps(
        {
            "judgments": [
                {
                    "candidate_id": "wrong",
                    "axis": context.axis,
                    "stance": "support",
                    "quote": "valid quote",
                    "document_sha256": "wrong",
                    "claim_type": "wrong",
                    "applicability": "product_model",
                    "direct_experience": False,
                }
            ]
        }
    )
    normalized, changes = _normalize_requested_proposals(raw, context)
    item = json.loads(normalized)["judgments"][0]
    assert {"candidate_id", "document_sha256", "claim_type", "applicability"} <= set(changes[0])
    assert item["candidate_id"] == context.candidate_id
    malformed, malformed_changes = _normalize_requested_proposals('{"judgments":[{"axis":"Pain"}]}', context)
    assert malformed_changes == []
    assert malformed == '{"judgments":[{"axis":"Pain"}]}'
