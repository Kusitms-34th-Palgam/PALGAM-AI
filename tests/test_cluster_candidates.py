from __future__ import annotations

import pytest

from palgam_ai.application.analysis.cluster_candidates import cluster_candidates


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
