from __future__ import annotations

import importlib.util
from pathlib import Path

from palgam_ai.domain.collection.models import CollectionStatus
from palgam_ai.infrastructure.collection.insane_search_evidence import EvidenceFetch

SCRIPT = Path(__file__).parents[1] / "scripts" / "collect_lg_opportunity_evidence.py"
SPEC = importlib.util.spec_from_file_location("lg_opportunity_collection", SCRIPT)
assert SPEC and SPEC.loader
collection = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collection)


class FakeCollector:
    def collect_original(self, url: str) -> EvidenceFetch:
        return EvidenceFetch(
            requested_url=url,
            status=CollectionStatus.COLLECTED,
            text="untrusted page",
            content_sha256="a" * 64,
            engine_stop_reason=None,
        )


def test_checkpoint_preserves_provenance_for_each_fixed_company_source() -> None:
    checkpoint = collection.collect_checkpoint(
        {
            "review_version": "lg-opportunity-v1",
            "sources": [
                {
                    "candidate_id": "robot-vacuum-arm",
                    "capability_taxonomy": "robot-vacuum/manipulator",
                    "company_key": "lg",
                    "kind": "product",
                    "name": "LG official robot-vacuum catalogue",
                    "source_role": "official_catalogue_anchor",
                    "url": "https://example.test/lg/catalogue",
                }
            ],
        },
        FakeCollector(),
    )

    page = checkpoint["pages"][0]
    assert checkpoint["schema"] == "palgam_ai.lg_opportunity_collection_checkpoint.v1"
    assert page["collection_status"] == "collected"
    assert page["document_sha256"] == "a" * 64
    assert page["content"] == "untrusted page"
    assert page["review_version"] == "lg-opportunity-v1"
    assert page["url"] == "https://example.test/lg/catalogue"


def test_profile_plan_expands_each_candidate_to_its_explicit_sources() -> None:
    checkpoint = collection.collect_checkpoint(
        {
            "review_version": "lg-opportunity-v1",
            "source_profiles": {
                "robot": [
                    {
                        "company_key": "lg",
                        "kind": "product",
                        "name": "LG robot catalogue",
                        "source_role": "official_catalogue_anchor",
                        "url": "https://example.test/lg",
                    }
                ]
            },
            "candidates": [
                {
                    "candidate_id": "robot-vacuum-arm",
                    "capability_taxonomy": "robot-vacuum/manipulator",
                    "source_profile": "robot",
                    "candidate_source": {
                        "company_key": "roborock",
                        "kind": "product",
                        "name": "Roborock product",
                        "source_role": "official_product",
                        "url": "https://example.test/roborock",
                    },
                }
            ],
        },
        FakeCollector(),
    )

    assert [page["company_key"] for page in checkpoint["pages"]] == ["lg", "roborock"]
    assert all(page["candidate_id"] == "robot-vacuum-arm" for page in checkpoint["pages"])
