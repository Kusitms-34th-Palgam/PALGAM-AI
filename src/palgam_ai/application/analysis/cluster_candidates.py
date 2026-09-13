"""Cluster fixed embedding vectors without an AI SDK or non-deterministic ordering."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from palgam_ai.domain.analysis.clustering import CandidateCluster


def cluster_candidates(
    embeddings: Mapping[str, Sequence[float]], *, similarity_threshold: float = 0.72
) -> tuple[CandidateCluster, ...]:
    """Return connected components of cosine-similar candidates in stable ID order."""

    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between -1 and 1")
    ordered = tuple(sorted(embeddings))
    vectors = {candidate_id: _normalized(embeddings[candidate_id]) for candidate_id in ordered}
    neighbors = {candidate_id: set() for candidate_id in ordered}
    for index, left in enumerate(ordered):
        for right in ordered[index + 1 :]:
            if _dot(vectors[left], vectors[right]) >= similarity_threshold:
                neighbors[left].add(right)
                neighbors[right].add(left)

    clusters: list[CandidateCluster] = []
    unvisited = set(ordered)
    while unvisited:
        root = min(unvisited)
        component = _component(root, neighbors)
        unvisited.difference_update(component)
        members = tuple(sorted(component))
        clusters.append(CandidateCluster(f"cluster:{members[0]}", members, similarity_threshold))
    return tuple(clusters)


def _normalized(vector: Sequence[float]) -> tuple[float, ...]:
    values = tuple(float(value) for value in vector)
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError("embedding vectors must be finite and non-empty")
    magnitude = math.sqrt(sum(value * value for value in values))
    if magnitude == 0:
        raise ValueError("embedding vectors must not be zero")
    return tuple(value / magnitude for value in values)


def _dot(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("embedding dimensions must match")
    return sum(first * second for first, second in zip(left, right, strict=True))


def _component(root: str, neighbors: Mapping[str, set[str]]) -> set[str]:
    found: set[str] = set()
    pending = [root]
    while pending:
        candidate_id = pending.pop()
        if candidate_id in found:
            continue
        found.add(candidate_id)
        pending.extend(sorted(neighbors[candidate_id] - found, reverse=True))
    return found
