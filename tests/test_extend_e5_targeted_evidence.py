import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from palgam_ai.application.analysis.adjudicate_stored_evidence import load_stored_contexts

_SPEC = importlib.util.spec_from_file_location(
    "extend_e5_targeted_evidence", Path(__file__).parents[1] / "scripts" / "extend_e5_targeted_evidence.py"
)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
extend_run = _MODULE.extend_run
load_manifest = _MODULE.load_manifest


class Result:
    verdict = "collected"

    def __init__(self, text: str):
        self.text = text

    def to_untrusted_text(self) -> str:
        return self.text


def _entity(candidate_id: str, title: str, aliases: list[list[str]]) -> dict:
    return {
        "id": candidate_id,
        "title": title,
        "identity_groups": aliases,
        "identity_alias_groups": aliases,
        "scoring_eligible": True,
    }


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    entities = [
        _entity("dyson 360 vis nav", "Dyson 360 Vis Nav", [["Dyson"], ["360 Vis Nav"]]),
        _entity("apple tv", "Apple TV", [["Apple"], ["TV"]]),
        _entity(
            "xiaomi dust mite vacuum cleaner",
            "Xiaomi Dust Mite Vacuum Cleaner",
            [["Xiaomi"], ["Dust Mite Vacuum Cleaner"]],
        ),
    ]
    (source / "entities.json").write_text(json.dumps({"entities": entities}), encoding="utf-8")
    (source / "unchanged.txt").write_text("immutable", encoding="utf-8")
    return source


def _manifest(tmp_path: Path, documents: list[dict]) -> Path:
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps({"schema": "palgam_ai.e5_targeted_evidence_manifest.v1", "documents": documents}), encoding="utf-8"
    )
    return path


def _doc(candidate_id="dyson-360-vis-nav", axis="Attention", url="https://example.test/vis-nav"):
    return {
        "candidate_id": candidate_id,
        "axis": axis,
        "url": url,
        "expected_identity_alias_groups": [["Dyson"], ["360 Vis Nav"]],
        "rationale": "Reviewed original.",
    }


def test_accepted_original_is_candidate_axis_bound_and_source_is_unchanged(tmp_path):
    source = _source(tmp_path)
    before = {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
    manifest = _manifest(tmp_path, [_doc()])
    output = tmp_path / "output"

    result = extend_run(
        source, output, manifest, lambda *_args, **_kwargs: Result("Dyson 360 Vis Nav has 14 reviews."), sleep=0
    )

    page = next((output / "targeted-pages").glob("*.json"))
    stored = json.loads(page.read_text(encoding="utf-8"))
    assert stored["entity"] == "dyson 360 vis nav"
    assert stored["axis"] == "Attention"
    assert stored["status"] == "collected"
    assert stored["sha256"] == hashlib.sha256(stored["text"].encode()).hexdigest()
    assert result["documents"][0]["status"] == "collected"
    assert any(
        context.candidate_id == "dyson 360 vis nav" and context.axis == "Attention"
        for context in load_stored_contexts(output)
    )
    assert before == {p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()}
    with pytest.raises(FileExistsError):
        extend_run(source, output, manifest, lambda *_args, **_kwargs: Result("Dyson 360 Vis Nav"), sleep=0)


@pytest.mark.parametrize(
    ("document", "message"),
    [
        (
            {
                **_doc(url="https://example.test/mismatch"),
                "expected_identity_alias_groups": [["Dyson"], ["V15 Detect"]],
            },
            "expected identity aliases",
        ),
        (
            {
                **_doc(candidate_id="xiaomi-dust-mite-vacuum-cleaner", url="https://example.test/xiaomi", axis="Pain"),
                "expected_identity_alias_groups": [["Xiaomi"], ["Dust Mite Vacuum Cleaner"]],
            },
            "model-ambiguous",
        ),
        (_doc(url="https://example.test/one"), "duplicate exact URL"),
    ],
)
def test_manifest_rejects_identity_ambiguity_and_duplicate_urls(tmp_path, document, message):
    source = _source(tmp_path)
    documents = [document]
    if message == "duplicate exact URL":
        documents.append(dict(document))
    with pytest.raises(ValueError, match=message):
        load_manifest(
            _manifest(tmp_path, documents),
            {item["id"]: item for item in json.loads((source / "entities.json").read_text())["entities"]},
        )


def test_service_and_fetch_failure_are_preserved_without_stopping(tmp_path):
    source = _source(tmp_path)
    apple = {
        "candidate_id": "apple-tv",
        "axis": "Attention",
        "url": "https://example.test/apple",
        "expected_identity_alias_groups": [["Apple"], ["TV"]],
        "rationale": "Reviewed hardware page.",
    }
    manifest = _manifest(tmp_path, [_doc(), apple])
    output = tmp_path / "output"

    def fetch(url, **_kwargs):
        if "vis-nav" in url:
            raise TimeoutError("bounded timeout")
        return Result("Apple TV+ streaming service has reviews.")

    result = extend_run(source, output, manifest, fetch, sleep=0)
    assert [item["status"] for item in result["documents"]] == ["failed", "failed"]
    rows = [json.loads(path.read_text(encoding="utf-8")) for path in (output / "targeted-pages").glob("*.json")]
    assert {row["error_category"] for row in rows} == {"TimeoutError", "ValueError"}
