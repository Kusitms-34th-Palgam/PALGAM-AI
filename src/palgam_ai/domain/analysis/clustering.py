"""Deterministic cluster output contracts; embeddings are provided at the boundary."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CandidateCluster:
    """A reproducible similarity component; labels/explanations are separate proposals."""

    cluster_id: str
    candidate_ids: tuple[str, ...]
    similarity_threshold: float
