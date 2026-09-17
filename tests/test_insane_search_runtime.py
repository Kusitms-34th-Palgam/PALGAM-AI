from __future__ import annotations

import sys
from types import ModuleType

import pytest

from palgam_ai.infrastructure.collection.insane_search_runtime import (
    INSANE_SEARCH_FETCHER_ENV,
    configured_insane_search_fetcher,
)


def test_runtime_loads_only_an_explicitly_configured_fetcher(monkeypatch: pytest.MonkeyPatch) -> None:
    module = ModuleType("fixture_insane_engine")

    def fetch(_url: str, **_kwargs: object) -> object:
        return object()

    module.fetch = fetch  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, module.__name__, module)

    assert configured_insane_search_fetcher({INSANE_SEARCH_FETCHER_ENV: "fixture_insane_engine:fetch"}) is fetch


def test_an_explicit_empty_environment_does_not_read_the_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(INSANE_SEARCH_FETCHER_ENV, "fixture_insane_engine:fetch")

    with pytest.raises(RuntimeError, match=INSANE_SEARCH_FETCHER_ENV):
        configured_insane_search_fetcher({})


@pytest.mark.parametrize("setting", ["", "module", "module:", ":fetch", "module:fetch:extra"])
def test_runtime_rejects_missing_or_malformed_fetcher_configuration(setting: str) -> None:
    with pytest.raises(RuntimeError, match=INSANE_SEARCH_FETCHER_ENV):
        configured_insane_search_fetcher({INSANE_SEARCH_FETCHER_ENV: setting})
