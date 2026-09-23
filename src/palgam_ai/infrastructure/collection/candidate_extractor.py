"""Deterministic candidate extraction from saved discovery observations."""

from __future__ import annotations

import re
from collections.abc import Iterable

from palgam_ai.domain.analysis.candidates import CandidateEntity, CandidateMention
from palgam_ai.domain.collection.frontier import TopicObservation
from palgam_ai.domain.collection.models import CollectionStatus

BRAND_RE = re.compile(
    r"\b(Roborock|Ninja|Breville|DREAME|Dreame|ECOVACS|Ecovacs|SwitchBot|Neakasa|Oura|Xreal|Sony|Apple|"
    r"Samsung|LG|IKEA|Kärcher|Karcher|Tineco|Shark|Dyson|Bissell|Levoit|Anker|Aqara|Philips|Xiaomi|"
    r"Haier|Leader|Womp|Luffu|Ome|Instant Pot|Amazon Echo|Homey|Stratasys|Wayfair|Lowe|GarageSmart|"
    r"Roomba|iRobot)\b"
)
MODEL_RE = re.compile(r"^[ \t]*((?:[A-Z0-9][\w./+-]*|[가-힣]+)(?:[ \t]+(?:[A-Z0-9][\w./+-]*|[가-힣]+)){0,4})")
TASK_PATTERNS = {
    "청소": r"vacuum|mop|clean|robot cleaner|청소|먼지",
    "세탁": r"wash|launder|dryer|steamer|garment|세탁|건조|다림",
    "주방": r"kitchen|cook|oven|fridge|blend|coffee|drink|frozen|fry|주방|조리",
    "수납": r"storage|organiz|shelf|cabinet|wardrobe|수납|정리",
    # A bare "air" also matches "Air Fryer", so air quality needs its own context.
    "공기": r"purif|humid|air[ -]?(?:condition|quality|clean)|\bfan\b|공기|가습",
    "반려": r"pet|litter|cat|dog|반려",
    "조명·분위기": r"light|lamp|projector|조명|프로젝터",
    "보안·센서": r"sensor|camera|lock|doorbell|보안|센서",
    "착용·건강": r"ring|band|wearable|health|웨어러블|건강",
    "제작": r"3d print|printer|프린팅",
}
STOP_WORDS = frozenset({"Store", "Korea", "Home", "The", "And", "For", "With", "New", "Best", "Top"})
GENERIC_PRODUCT_WORDS = frozenset(
    {
        "Fall",
        "Spring",
        "Summer",
        "Winter",
        "Trend",
        "Trends",
        "Collection",
        "Collections",
        "Ideas",
    }
)
VENUE_HEAD_WORDS = frozenset({"Beauty", "Salon", "Restaurant", "Cafe", "Store", "Hotel", "Clinic", "School"})


def extract_candidates(observations: Iterable[TopicObservation]) -> tuple[CandidateEntity, ...]:
    """Extract only identifiable product/model candidates from display summaries."""

    candidates: dict[str, dict[str, object]] = {}
    for observation in observations:
        if observation.status is not CollectionStatus.COLLECTED or not observation.display_summary:
            continue
        summary = observation.display_summary
        for match in BRAND_RE.finditer(summary):
            brand = match.group(1)
            product_or_model = _product_or_model(summary[match.end() :])
            if not product_or_model:
                continue
            candidate_id = _candidate_id(brand, product_or_model)
            if not candidate_id:
                continue
            quote = _sentence(summary, match.start(), match.end())
            entry = candidates.setdefault(
                candidate_id,
                {
                    "brand": brand,
                    "product_or_model": product_or_model,
                    "tasks": set(),
                    "mentions": [],
                },
            )
            entry["tasks"].update(_tasks_for(quote or summary))  # type: ignore[union-attr]
            entry["mentions"].append(  # type: ignore[union-attr]
                CandidateMention(
                    topic_slug=observation.slug,
                    topic_url=observation.requested_url,
                    quote=quote[:400],
                    observation_sha256=observation.content_sha256,
                )
            )
    return tuple(
        CandidateEntity(
            candidate_id=candidate_id,
            brand=str(entry["brand"]),
            product_or_model=str(entry["product_or_model"]),
            household_tasks=tuple(sorted(entry["tasks"])),  # type: ignore[arg-type]
            mentions=tuple(entry["mentions"]),  # type: ignore[arg-type]
        )
        for candidate_id, entry in sorted(candidates.items())
        if entry["tasks"]
    )


def _product_or_model(tail: str) -> str | None:
    match = MODEL_RE.match(tail)
    if not match:
        return None
    words = [word for word in match.group(1).split() if word not in STOP_WORDS]
    if not words or all(word in GENERIC_PRODUCT_WORDS or word.isdecimal() for word in words):
        return None
    if words[0] in VENUE_HEAD_WORDS:
        return None
    return " ".join(words) or None


def _candidate_id(brand: str, product_or_model: str) -> str:
    normalized = re.sub(r"[^0-9a-z가-힣]+", " ", f"{brand} {product_or_model}".casefold()).strip()
    return " ".join(dict.fromkeys(normalized.split()))[:60]


def _sentence(summary: str, start: int, end: int) -> str:
    sentence_start = summary.rfind(".", 0, start) + 1
    sentence_end = summary.find(".", end)
    return summary[sentence_start : sentence_end if sentence_end > 0 else len(summary)].strip()


def _tasks_for(text: str) -> set[str]:
    return {task for task, pattern in TASK_PATTERNS.items() if re.search(pattern, text, re.IGNORECASE)}
