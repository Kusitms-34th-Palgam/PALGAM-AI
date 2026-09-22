from __future__ import annotations

import hashlib
import json

import pytest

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


def test_nested_review_info_is_extracted_from_the_one_exact_product_object() -> None:
    payload = {
        "page": {
            "product": {
                "@type": "Product",
                "name": "Acme X1",
                "reviewInfo": {"averageRating": "4.8", "reviewCount": "61"},
            },
            "recommendations": [{"name": "Acme X1", "reviewCount": 999}],
        }
    }
    attention = next(item for item in _extract(payload) if item.axis == "Attention")
    assert json.loads(attention.excerpt) == {"product": "Acme X1", "rating": 4.8, "review_count": 61.0}
    assert attention.provenance["json_path"].endswith(".reviewInfo")


def test_unrelated_nested_review_total_does_not_cross_product_or_object_boundaries() -> None:
    payload = {
        "@type": "Product",
        "name": "Acme X1",
        "recommendations": {"reviewInfo": {"reviewCount": 999}},
    }
    assert _extract(payload) == ()


def test_microdata_rating_is_bound_to_its_exact_product_scope() -> None:
    text = """
    <section itemscope itemtype="https://schema.org/Product">
      <meta itemprop="name" content="Acme X1">
      <div itemprop="aggregateRating" itemscope itemtype="https://schema.org/AggregateRating">
        <meta itemprop="ratingValue" content="4.7"><meta itemprop="ratingCount" content="391">
      </div>
    </section>
    <section itemscope itemtype="https://schema.org/Product">
      <meta itemprop="name" content="Other X1"><meta itemprop="ratingCount" content="999">
    </section>
    """
    contexts = extract_structured_evidence(text, ENTITY, source_url="https://example.test/x1", document_sha256="a" * 64)
    attention = next(item for item in contexts if item.axis == "Attention")
    assert json.loads(attention.excerpt)["review_count"] == 391.0
    assert attention.provenance["json_path"] == "payload[-1]microdata[1].aggregateRating"


@pytest.mark.parametrize(
    ("entity", "payload", "count"),
    [
        (
            {"identity_groups": [["Amazon Echo"], ["Show 8"]]},
            {"name": "Amazon Echo Show 8", "reviewInfo": {"averageRating": 4.6, "reviewCount": 164}},
            164,
        ),
        (
            {"identity_groups": [["Dyson"], ["Spot+Scrub"]]},
            {"name": "Dyson Spot+Scrub", "reviewInfo": {"averageRating": 4.5, "reviewCount": 61}},
            61,
        ),
        (
            {"identity_groups": [["Roborock"], ["Saros Z70"]]},
            {"name": "Roborock Saros Z70", "aggregateRating": {"ratingValue": 4.7, "ratingCount": 15}},
            15,
        ),
        (
            {"identity_groups": [["Shark"], ["HV302"]]},
            {"name": "Shark HV302 Rocket Pet", "aggregateRating": {"ratingValue": 4.4, "ratingCount": 391}},
            391,
        ),
        (
            {"identity_groups": [["Instant Pot"], ["Duo"]]},
            {"name": "Instant Pot Duo", "reviewInfo": {"averageRating": 4.8, "reviewCount": 558}},
            558,
        ),
    ],
)
def test_compact_retailer_product_shapes_preserve_positive_attention(entity, payload, count) -> None:
    attention = next(
        item
        for item in extract_structured_evidence(
            json.dumps({"page": {"product": payload}}),
            entity,
            source_url="https://retailer.test/product",
            document_sha256="a" * 64,
        )
        if item.axis == "Attention"
    )
    assert json.loads(attention.excerpt)["review_count"] == float(count)
    assert attention.provenance["source_fields"]["review_count"] == float(count)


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


@pytest.mark.parametrize(
    "name",
    [
        "Replacement brush for Acme X1",
        "Acme X1 compatible with spare parts kit",
        "적합 (Acme X1) 교체 예비 부품",
    ],
)
def test_accessory_listings_are_not_the_candidate_product(name: str) -> None:
    assert _extract({"@type": "Product", "name": name, "offers": {"availability": "InStock"}}) == ()


def test_identity_tolerates_separator_rendering_but_not_a_different_model() -> None:
    entity = {"identity_groups": [["Shark"], ["Rotator Powered Lift-Away TruePet NV752"]]}
    text = json.dumps(
        {"@type": "Product", "name": "Shark NV752 Rotator Powered Lift Away True Pet Vacuum", "reviewCount": 84}
    )
    records = extract_structured_evidence(
        text, entity, source_url="https://retailer.test/p", document_sha256="a" * 64
    )

    assert [item.axis for item in records] == ["Attention"]
    other = json.dumps({"@type": "Product", "name": "Shark NV751 Rotator Lift Away Vacuum", "reviewCount": 84})
    assert extract_structured_evidence(
        other, entity, source_url="https://retailer.test/p", document_sha256="a" * 64
    ) == ()


def test_repeated_hydration_records_with_one_count_are_one_product() -> None:
    payload = [
        {"name": {"short": "Acme X1"}, "skuId": "42", "reviewInfo": {"reviewCount": 8}},
        {"name": {"short": "Acme X1"}, "skuId": "42", "reviewInfo": {"averageRating": 4.5, "reviewCount": 8}},
    ]
    contexts = _extract(payload)

    assert [item.axis for item in contexts] == ["Attention"]
    assert contexts[0].provenance["source_fields"]["review_count"] == 8
    assert contexts[0].provenance["source_fields"]["rating"] == 4.5


def test_repeated_hydration_records_with_conflicting_counts_are_rejected() -> None:
    payload = [
        {"name": {"short": "Acme X1"}, "skuId": "one", "reviewInfo": {"reviewCount": 4}},
        {"name": {"short": "Acme X1"}, "skuId": "two", "reviewInfo": {"reviewCount": 5}},
    ]

    assert _extract(payload) == ()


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


def test_large_product_page_is_parsed_but_an_oversized_document_fails_closed() -> None:
    entity = {"identity_groups": [["Acme"], ["X1"]]}
    payload = json.dumps({"@type": "Product", "name": "Acme X1", "reviewCount": 219})
    filler = "<div>" + ("x" * 3_000_000) + "</div>"
    page = f'{filler}<script type="application/ld+json">{payload}</script>'
    records = extract_structured_evidence(
        page, entity, source_url="https://brand.test/p", document_sha256="a" * 64
    )

    assert [item.axis for item in records] == ["Attention"]
    oversized = ("y" * 9_000_000) + page
    assert extract_structured_evidence(
        oversized, entity, source_url="https://brand.test/p", document_sha256="a" * 64
    ) == ()


def test_caps_and_generic_keys_fail_closed() -> None:
    deep: object = {"name": "Acme X1", "reviewCount": 7}
    for _ in range(30):
        deep = {"child": deep}
    assert _extract(deep) == ()
    contexts = _extract({"name": "Acme X1", "reviewCount": 7, "siteSecret": "ignored"})
    assert all("siteSecret" not in item.excerpt for item in contexts)
