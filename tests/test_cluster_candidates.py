from __future__ import annotations

import pytest

from palgam_ai.application.analysis.cluster_candidates import cluster_candidate_profiles, cluster_candidates
from palgam_ai.domain.analysis.clustering import ClusterCandidate


def test_clustering_is_deterministic_and_keeps_unrelated_candidates_separate() -> None:
    clusters = cluster_candidates(
        {"c": (0.0, 1.0), "a": (1.0, 0.0), "b": (0.9, 0.1), "d": (-1.0, 0.0)},
        similarity_threshold=0.8,
    )

    assert [(cluster.cluster_id, cluster.candidate_ids) for cluster in clusters] == [
        ("cluster:a", ("a", "b")),
        ("cluster:c", ("c",)),
        ("cluster:d", ("d",)),
    ]


def test_clustering_rejects_invalid_embedding_inputs() -> None:
    with pytest.raises(ValueError, match="zero"):
        cluster_candidates({"a": (0.0, 0.0)})
    with pytest.raises(ValueError, match="dimensions"):
        cluster_candidates({"a": (1.0,), "b": (1.0, 0.0)})


def test_profile_clusters_do_not_mix_unrelated_products_and_tasks_and_keep_evidence_links() -> None:
    clusters = cluster_candidate_profiles(
        (
            ClusterCandidate("vacuum-a", (1.0, 0.0), "vacuum", ("청소",), ("doc-a",)),
            ClusterCandidate("vacuum-b", (0.9, 0.1), "vacuum", ("청소",), ("doc-b",)),
            ClusterCandidate("washer", (0.99, 0.01), "washer", ("세탁",), ("doc-c",)),
        ),
        similarity_threshold=0.8,
    )

    assert [(cluster.candidate_ids, cluster.evidence_document_ids) for cluster in clusters] == [
        (("vacuum-a", "vacuum-b"), ("doc-a", "doc-b")),
        (("washer",), ("doc-c",)),
    ]


def test_profile_clusters_require_a_shared_boundary_for_each_similarity_link() -> None:
    clusters = cluster_candidate_profiles(
        (
            ClusterCandidate("a", (1.0, 0.0), "vacuum", ("청소",), ()),
            ClusterCandidate("b", (0.9, 0.1), "vacuum", ("세탁",), ()),
            ClusterCandidate("c", (0.8, 0.2), "washer", ("세탁",), ()),
            ClusterCandidate("d", (0.7, 0.3), "dryer", ("건조",), ()),
        ),
        similarity_threshold=0.8,
    )

    assert [cluster.candidate_ids for cluster in clusters] == [("a", "b", "c"), ("d",)]


def test_profile_clusters_do_not_treat_blank_family_or_task_as_a_shared_boundary() -> None:
    clusters = cluster_candidate_profiles(
        (
            ClusterCandidate("blank-family-a", (1.0, 0.0), "", ("청소",), ()),
            ClusterCandidate("blank-family-b", (0.9, 0.1), " ", ("세탁",), ()),
            ClusterCandidate("blank-task-a", (0.8, 0.2), "dryer", ("",), ()),
            ClusterCandidate("blank-task-b", (0.7, 0.3), "washer", (" ",), ()),
        ),
        similarity_threshold=0.8,
    )

    assert [cluster.candidate_ids for cluster in clusters] == [
        ("blank-family-a",),
        ("blank-family-b",),
        ("blank-task-a",),
        ("blank-task-b",),
    ]
