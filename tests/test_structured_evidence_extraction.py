from __future__ import annotations

import hashlib
import json

from palgam_ai.application.analysis.extract_structured_evidence import extract_structured_evidence

ENTITY = {
    "id": "acme-x1",
    "identity_alias_groups": [["Acme"], ["X1"]],
    "product_or_model": "X1",
}


def _extract(payload: object):
    text = json.dumps(payload, ensure_ascii=False)
    return extract_structured_evidence(
        text, ENTITY, source_url="https://example.test/x1", document_sha256=hashlib.sha256(text.encode()).hexdigest()
    )


def test_json_ld_rating_specs_and_review_are_candidate_bound() -> None:
    contexts = _extract(
        {
            "@type": "Product",
            "name": "Acme X1",
            "sku": "X1-42",
            "availability": "InStock",
            "reviewCount": 12,
            "ratingValue": 4.5,
            "battery": "60 min",
            "review": {"reviewBody": "I bought it and it is noisy.", "reviewId": "r1", "verifiedPurchase": True},
        }
    )
    by_axis = {item.axis: item for item in contexts}
    assert set(by_axis) == {"Attention", "Product", "Technology", "Pain", "Commitment"}
    assert '"review_count":12' in by_axis["Attention"].excerpt
    assert by_axis["Pain"].provenance["original_url"] == "https://example.test/x1"
    assert by_axis["Pain"].provenance["source_fields"]["verifiedPurchase"] is True


def test_nested_and_escaped_hydration_payloads_are_parsed() -> None:
    nested = {
        "props": {
            "pageProps": {
                "product": {"name": "Acme X1", "ratingCount": 9, "availabilityStatus": "available"}
            }
        }
    }
    escaped = json.dumps(nested)
    text = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(escaped)}</script>'
    contexts = extract_structured_evidence(text, ENTITY, source_url="https://example.test/x1", document_sha256="a" * 64)
    assert {item.axis for item in contexts} == {"Attention", "Product"}


def test_invalid_counts_carousels_mismatch_and_ambiguity_are_rejected() -> None:
    payload = {
        "products": [
            {"name": "Acme X1", "reviewCount": 0},
            {"name": "Acme X1", "ratingCount": "NaN"},
            {"name": "Other X1", "reviewCount": 44},
            {"name": "Acme X2", "reviewCount": 55},
        ]
    }
    assert _extract(payload) == ()


def test_negative_count_and_multiple_matching_product_records_are_rejected() -> None:
    assert _extract({"name": "Acme X1", "reviewCount": -1}) == ()
    assert _extract(
        {
            "products": [
                {"name": "Acme X1", "sku": "one", "reviewCount": 4},
                {"name": "Acme X1", "sku": "two", "reviewCount": 5},
            ]
        }
    ) == ()


def test_candidate_sku_binds_a_product_without_candidate_specific_logic() -> None:
    entity = {"identity_alias_groups": [["Acme"]], "sku": "ACME-42"}
    text = json.dumps({"name": "Acme cleaner", "sku": "ACME-42", "reviewCount": 3})
    contexts = extract_structured_evidence(text, entity, source_url="https://example.test/p", document_sha256="b" * 64)
    assert [item.axis for item in contexts] == ["Attention"]


def test_review_under_wrong_product_is_not_attributed_and_duplicates_are_collapsed() -> None:
    payload = {
        "items": [
            {"name": "Other X1", "reviewCount": 8, "review": {"reviewBody": "wrong product"}},
            {
                "name": "Acme X1",
                "reviewCount": 8,
                "review": [
                    {"reviewBody": "exact body", "rating": 2},
                    {"reviewBody": "exact body", "rating": 2},
                ],
            },
        ]
    }
    contexts = _extract(payload)
    assert len([item for item in contexts if item.axis == "Pain"]) == 1
    assert all("wrong product" not in item.excerpt for item in contexts)


def test_caps_and_generic_keys_fail_closed() -> None:
    deep: object = {"name": "Acme X1", "reviewCount": 7}
    for _ in range(30):
        deep = {"child": deep}
    assert _extract(deep) == ()
    contexts = _extract({"name": "Acme X1", "reviewCount": 7, "siteSecret": "ignored"})
    assert all("siteSecret" not in item.excerpt for item in contexts)
