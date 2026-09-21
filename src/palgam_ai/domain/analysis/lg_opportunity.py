"""Normalized internal-review fields for LG opportunity assessments."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class InternalCheckType(StrEnum):
    TARGET_CUSTOMER = "TARGET_CUSTOMER"
    SALES_CHANNEL = "SALES_CHANNEL"
    COST_STRUCTURE = "COST_STRUCTURE"
    DEVELOPMENT_EFFORT = "DEVELOPMENT_EFFORT"
    STRATEGIC_PRIORITY = "STRATEGIC_PRIORITY"
    TECHNICAL_FEASIBILITY = "TECHNICAL_FEASIBILITY"
    REGULATORY_COMPLIANCE = "REGULATORY_COMPLIANCE"
    PRODUCT_COMPATIBILITY = "PRODUCT_COMPATIBILITY"
    SAFETY = "SAFETY"
    CUSTOMER_VALUE = "CUSTOMER_VALUE"
    PARTNERSHIP_MODEL = "PARTNERSHIP_MODEL"
    OTHER = "OTHER"


class InternalCheckStatus(StrEnum):
    HOLD = "HOLD"
    CONFIRMED = "CONFIRMED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class LgOpportunityScopeStatus(StrEnum):
    """Whether a frontier seed can receive an LG opportunity assessment."""

    IN_SCOPE = "IN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    INVALID_IDENTITY = "INVALID_IDENTITY"
    NOT_COMPARABLE = "NOT_COMPARABLE"


@dataclass(frozen=True, slots=True)
class InternalCheck:
    type: InternalCheckType
    status: InternalCheckStatus
    note: str | None = None

    def as_response(self) -> dict[str, str | None]:
        return {"type": self.type, "status": self.status, "note": self.note}

    @classmethod
    def from_mapping(cls, value: Any) -> InternalCheck:
        if not isinstance(value, dict) or set(value) != {"type", "status", "note"}:
            raise ValueError("internal check requires exactly type, status, and note")
        note = value["note"]
        if note is not None and (not isinstance(note, str) or not note.strip()):
            raise ValueError("internal check note must be a non-empty string or null")
        try:
            return cls(type=InternalCheckType(value["type"]), status=InternalCheckStatus(value["status"]), note=note)
        except ValueError as error:
            raise ValueError("internal check type or status is invalid") from error
