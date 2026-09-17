"""Cluster fixed embedding vectors without an AI SDK or non-deterministic ordering."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from palgam_ai.domain.analysis.clustering import CandidateCluster, ClusterCandidate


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


def cluster_candidate_profiles(
    candidates: Sequence[ClusterCandidate], *, similarity_threshold: float = 0.72
) -> tuple[CandidateCluster, ...]:
    """Cluster only similar candidates sharing a product family or household task.

    This guarded entry point is used when candidate metadata is available.  The
    embedding-only helper remains for legacy callers that cannot provide the
    boundary data and therefore cannot claim a product/task-safe cluster.
    """

    by_id = {candidate.candidate_id: candidate for candidate in candidates}
    if len(by_id) != len(candidates):
        raise ValueError("candidate IDs must be unique")
    clusters = _profile_components(by_id, similarity_threshold)
    return tuple(
        CandidateCluster(
            cluster.cluster_id,
            cluster.candidate_ids,
            cluster.similarity_threshold,
            evidence_document_ids=_cluster_evidence_document_ids(cluster, by_id),
        )
        for cluster in clusters
    )


def _cluster_evidence_document_ids(
    cluster: CandidateCluster, candidates: Mapping[str, ClusterCandidate]
) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                document_id
                for candidate_id in cluster.candidate_ids
                for document_id in candidates[candidate_id].evidence_document_ids
            }
        )
    )


def _profile_components(
    candidates: Mapping[str, ClusterCandidate], similarity_threshold: float
) -> tuple[CandidateCluster, ...]:
    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between -1 and 1")
    ordered = tuple(sorted(candidates))
    vectors = {candidate_id: _normalized(candidates[candidate_id].embedding) for candidate_id in ordered}
    neighbors = {candidate_id: set() for candidate_id in ordered}
    for index, left in enumerate(ordered):
        for right in ordered[index + 1 :]:
            if (
                _shares_boundary(candidates[left], candidates[right])
                and _dot(vectors[left], vectors[right]) >= similarity_threshold
            ):
                neighbors[left].add(right)
                neighbors[right].add(left)
    clusters: list[CandidateCluster] = []
    unvisited = set(ordered)
    while unvisited:
        root = min(unvisited)
        members = tuple(sorted(_component(root, neighbors)))
        unvisited.difference_update(members)
        clusters.append(CandidateCluster(f"cluster:{members[0]}", members, similarity_threshold))
    return tuple(clusters)


def _shares_boundary(left: ClusterCandidate, right: ClusterCandidate) -> bool:
    left_family = left.product_family.strip().casefold()
    right_family = right.product_family.strip().casefold()
    shared_family = bool(left_family) and left_family == right_family
    left_tasks = {task.strip().casefold() for task in left.household_tasks if task.strip()}
    right_tasks = {task.strip().casefold() for task in right.household_tasks if task.strip()}
    return shared_family or bool(left_tasks & right_tasks)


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
