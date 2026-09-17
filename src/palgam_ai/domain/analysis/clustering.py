"""Deterministic cluster output contracts; embeddings are provided at the boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class ClusterCandidate:
    """A candidate vector with the product and customer-task boundaries it may share."""

    candidate_id: str
    embedding: Sequence[float]
    product_family: str
    household_tasks: tuple[str, ...]
    evidence_document_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CandidateCluster:
    """A reproducible similarity component; labels/explanations are separate proposals."""

    cluster_id: str
    candidate_ids: tuple[str, ...]
    similarity_threshold: float
    rule_version: str = "cosine-connected-components/v1"
    evidence_document_ids: tuple[str, ...] = ()
