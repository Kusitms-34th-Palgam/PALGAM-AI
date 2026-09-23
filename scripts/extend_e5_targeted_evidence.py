"""Append reviewed, candidate-bound originals to a new immutable E5 evidence run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[1]
AXES = frozenset({"Pain", "Attention", "Product", "Technology", "Commitment"})
CANONICAL_IDS = frozenset(
    {
        "apple-tv",
        "dyson-360-vis-nav",
        "dyson-v15-detect",
        "philips-hue",
        "roborock-saros-10r",
        "shark-wandvac",
        "xiaomi-dust-mite-vacuum-cleaner",
    }
)
SEARCH_HOSTS = frozenset({"google.com", "bing.com", "search.naver.com", "duckduckgo.com"})
MISSING_TARGET_AXES = {
    "apple-tv": frozenset({"Attention"}),
    "dyson-360-vis-nav": frozenset({"Attention"}),
    "dyson-v15-detect": frozenset({"Pain"}),
    "roborock-saros-10r": frozenset({"Attention", "Commitment"}),
    "shark-wandvac": frozenset({"Attention", "Commitment"}),
    "xiaomi-dust-mite-vacuum-cleaner": frozenset({"Pain", "Attention", "Commitment"}),
}


def canonical_candidate_id(value: str) -> str:
    return "-".join(value.strip().lower().split())


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(path for path in root.rglob("*") if path.is_file())
    }


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_original_url(url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        return False
    host = parts.hostname.lower()
    return not any(host == blocked or host.endswith("." + blocked) for blocked in SEARCH_HOSTS)


def _expected_aliases(entity: dict[str, Any]) -> list[list[str]]:
    aliases = entity.get("identity_alias_groups") or entity.get("identity_groups")
    if not isinstance(aliases, list) or not all(isinstance(group, list) and group for group in aliases):
        raise ValueError(f"candidate has no exact identity aliases: {entity['id']}")
    return aliases


def _matches_identity(text: str, aliases: list[list[str]]) -> bool:
    folded = text.casefold()
    return all(any(alias.casefold() in folded for alias in group) for group in aliases)


def _reject_ambiguous_identity(candidate_id: str, text: str) -> str | None:
    folded = text.casefold()
    if candidate_id == "apple-tv" and "apple tv+" in folded:
        return "Apple TV+ service evidence cannot be attached to Apple TV hardware"
    if candidate_id == "xiaomi-dust-mite-vacuum-cleaner":
        return "Xiaomi Dust Mite Vacuum Cleaner has no exact model identifier; generic Xiaomi evidence is ambiguous"
    return None


def load_manifest(path: Path, entities: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    payload = _load_json(path)
    documents = payload.get("documents") if isinstance(payload, dict) else None
    if payload.get("schema") != "palgam_ai.e5_targeted_evidence_manifest.v1" or not isinstance(documents, list):
        raise ValueError("manifest must use palgam_ai.e5_targeted_evidence_manifest.v1 and documents")
    seen_urls: set[str] = set()
    validated: list[dict[str, Any]] = []
    for entry in documents:
        if not isinstance(entry, dict):
            raise ValueError("manifest documents must be objects")
        required = {"candidate_id", "axis", "url", "expected_identity_alias_groups", "rationale"}
        if set(entry) != required:
            raise ValueError("manifest document has unknown or missing fields")
        candidate_id, axis, url = entry["candidate_id"], entry["axis"], entry["url"]
        if not all(isinstance(value, str) and value.strip() for value in (candidate_id, axis, url, entry["rationale"])):
            raise ValueError("manifest candidate_id, axis, url, and rationale must be non-empty strings")
        canonical = canonical_candidate_id(candidate_id)
        if canonical not in CANONICAL_IDS or canonical not in {canonical_candidate_id(key) for key in entities}:
            raise ValueError(f"unknown candidate: {candidate_id}")
        if axis not in AXES:
            raise ValueError(f"unknown axis: {axis}")
        if axis not in MISSING_TARGET_AXES.get(canonical, frozenset()):
            raise ValueError(f"axis is not a missing targeted axis: {candidate_id}/{axis}")
        if url in seen_urls:
            raise ValueError(f"duplicate exact URL: {url}")
        if not _safe_original_url(url):
            raise ValueError(f"URL is not an allowed original: {url}")
        entity_key = next(key for key in entities if canonical_candidate_id(key) == canonical)
        expected = _expected_aliases(entities[entity_key])
        if entry["expected_identity_alias_groups"] != expected:
            raise ValueError(f"expected identity aliases do not exactly match candidate: {candidate_id}")
        if canonical == "xiaomi-dust-mite-vacuum-cleaner":
            raise ValueError("Xiaomi candidate is model-ambiguous and cannot receive targeted evidence")
        seen_urls.add(url)
        validated.append({**entry, "entity": entity_key, "canonical_candidate_id": canonical})
    return validated


def _copy_immutable(source: Path, output: Path) -> None:
    if output.exists():
        raise FileExistsError("output run must be absent")
    temporary = output.with_name(f".{output.name}.creating-{os.getpid()}")
    if temporary.exists():
        raise FileExistsError(f"temporary output exists: {temporary}")
    try:
        shutil.copytree(source, temporary, copy_function=os.link)
    except OSError:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    temporary.replace(output)


def _record_path(run: Path, candidate_id: str, axis: str, url: str) -> Path:
    digest = hashlib.sha256(url.encode()).hexdigest()[:16]
    return run / "targeted-pages" / f"{candidate_id}--{digest}--{axis.lower()}.json"


def extend_run(
    source_run: Path,
    output_run: Path,
    manifest_path: Path,
    fetch: Callable[..., Any],
    *,
    timeout: float = 25,
    sleep: float = 1.5,
) -> dict[str, Any]:
    """Create one append-only extension; each failed fetch is preserved independently."""

    if not source_run.is_dir():
        raise ValueError("source run must exist")
    entities_payload = _load_json(source_run / "entities.json")
    entities = {item["id"]: item for item in entities_payload["entities"]}
    documents = load_manifest(manifest_path, entities)
    source_hashes = _file_hashes(source_run)
    _copy_immutable(source_run, output_run)
    results = []
    for index, entry in enumerate(documents):
        fetched_at = datetime.now(UTC).isoformat()
        record = {
            "entity": entry["entity"],
            "axis": entry["axis"],
            "intent": "support",
            "kind": "original",
            "url": entry["url"],
            "source_group": urlsplit(entry["url"]).hostname,
            "status": "failed",
            "fetched_at": fetched_at,
            "observed_utc": fetched_at,
            "rationale": entry["rationale"],
            "expected_identity_alias_groups": entry["expected_identity_alias_groups"],
            "text": "",
            "text_sha256": _sha256(""),
            "sha256": _sha256(""),
            "relevance": "unavailable",
        }
        try:
            result = fetch(entry["url"], timeout=timeout)
            text = result.to_untrusted_text()
            if not isinstance(text, str) or not text.strip():
                raise ValueError("fetch returned no original text")
            identity_error = _reject_ambiguous_identity(entry["canonical_candidate_id"], text)
            if identity_error:
                raise ValueError(identity_error)
            if not _matches_identity(text, entry["expected_identity_alias_groups"]):
                raise ValueError("fetched original does not contain the exact expected model identity")
            record.update(status="collected", relevance="relevant", verdict=getattr(result, "verdict", None), text=text)
        except Exception as error:  # preserve bounded per-document failure without stopping other URLs
            record["error_category"] = type(error).__name__
            record["error"] = str(error)[:300]
        record["text_sha256"] = _sha256(record["text"])
        record["sha256"] = record["text_sha256"]
        path = _record_path(output_run, entry["canonical_candidate_id"], entry["axis"], entry["url"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        results.append(
            {
                "candidate_id": entry["canonical_candidate_id"],
                "axis": entry["axis"],
                "url": entry["url"],
                "status": record["status"],
                "sha256": record["sha256"],
            }
        )
        if index < len(documents) - 1 and sleep:
            time.sleep(sleep)
    metadata = {
        "schema": "palgam_ai.e5_targeted_evidence_extension.v1",
        "source_run": str(source_run.resolve()),
        "source_sha256": source_hashes,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "documents": results,
    }
    (output_run / "targeted-evidence-extension-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def _load_engine(engine_root: Path) -> Callable[..., Any]:
    sys.path.insert(0, str(engine_root))
    from engine import fetch  # noqa: PLC0415

    return fetch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", required=True, type=Path)
    parser.add_argument("--output-run", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--engine-root", type=Path, default=Path.home() / ".codex" / "skills" / "insane-search")
    parser.add_argument("--timeout", type=float, default=25)
    parser.add_argument("--sleep", type=float, default=1.5)
    args = parser.parse_args()
    metadata = extend_run(
        args.source_run,
        args.output_run,
        args.manifest,
        _load_engine(args.engine_root),
        timeout=args.timeout,
        sleep=args.sleep,
    )
    print(json.dumps(metadata["documents"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
