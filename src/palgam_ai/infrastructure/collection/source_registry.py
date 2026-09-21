"""Public API source inventory without analysis or scoring interpretation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PublicApiSource:
    """Stable source metadata needed before an adapter is implemented."""

    source_id: str
    credential_environment_variables: tuple[str, ...] = ()


PUBLIC_API_SOURCES: tuple[PublicApiSource, ...] = (
    PublicApiSource("hn"),
    PublicApiSource("arxiv"),
    PublicApiSource("apple_app_store"),
    PublicApiSource("github", ("GITHUB_TOKEN",)),
    PublicApiSource("hugging_face", ("HF_TOKEN",)),
    PublicApiSource("youtube", ("YOUTUBE_API_KEY",)),
    PublicApiSource("naver_news", ("NAVER_API_HUB_KEY_ID", "NAVER_API_HUB_KEY")),
    PublicApiSource("naver_shopping", ("NAVER_DEVELOPERS_CLIENT_ID", "NAVER_DEVELOPERS_CLIENT_SECRET")),
)


def audit_public_api_sources(sources: tuple[PublicApiSource, ...] = PUBLIC_API_SOURCES) -> None:
    """Reject ambiguous registrations before they are used by an application service."""

    source_ids = [source.source_id for source in sources]
    if len(source_ids) != len(set(source_ids)):
        raise ValueError("public API source registry contains duplicate source IDs")
    if any(not source_id.strip() for source_id in source_ids):
        raise ValueError("public API source registry contains a blank source ID")
