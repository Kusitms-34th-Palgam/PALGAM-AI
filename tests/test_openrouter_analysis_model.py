from __future__ import annotations

import json
import urllib.error
from io import BytesIO

import pytest

from palgam_ai.application.analysis.adjudicate_evidence import AnalysisModelFailure
from palgam_ai.infrastructure.analysis.openrouter import (
    OpenAICompatibleAnalysisModel,
    OpenRouterAnalysisModel,
    configured_opencodex_model,
    configured_openrouter_model,
)


class Response:
    def __enter__(self) -> Response:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int = -1) -> bytes:
        return json.dumps({"choices": [{"message": {"content": '{"judgments":[]}'}}]}).encode()


def test_openrouter_adapter_prompts_for_schema_without_leaking_key(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    def urlopen(request, timeout: float):  # noqa: ANN001
        captured["timeout"] = timeout
        captured["auth"] = request.headers["Authorization"]
        captured["payload"] = json.loads(request.data.decode())
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    model = OpenRouterAnalysisModel(api_key="secret", model="fixture-primary", fallback_models=())

    content = model.propose(prompt="fixture", schema={"type": "object"})

    assert content == '{"judgments":[]}'
    assert model.last_model == "fixture-primary"
    assert captured["auth"] == "Bearer secret"
    assert captured["payload"]["model"] == "fixture-primary"
    assert captured["payload"]["max_tokens"] == 600
    assert '"type":"object"' in captured["payload"]["messages"][0]["content"]


def test_openrouter_adapter_falls_back_after_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    requested_models: list[str] = []

    class InvalidResponse(Response):
        def read(self, _limit: int = -1) -> bytes:
            return json.dumps({"choices": [{"message": {"content": "not json"}}]}).encode()

    def urlopen(request, timeout: float):  # noqa: ANN001
        del timeout
        requested_models.append(json.loads(request.data.decode())["model"])
        return InvalidResponse() if requested_models[-1] == "primary" else Response()

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    model = OpenRouterAnalysisModel(
        api_key="secret", model="primary", fallback_models=("fallback",), retry_delay_seconds=0
    )

    assert model.propose(prompt="fixture", schema={"type": "object"}) == '{"judgments":[]}'
    assert requested_models == ["primary", "fallback"]
    assert model.last_model == "fallback"


def test_openrouter_adapter_stops_fallback_after_auth_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = 0

    def unauthorized(_request, timeout: float):  # noqa: ANN001
        nonlocal requests
        del timeout
        requests += 1
        raise urllib.error.HTTPError("https://openrouter.test", 401, "unauthorized", {}, BytesIO())

    monkeypatch.setattr("urllib.request.urlopen", unauthorized)
    model = OpenRouterAnalysisModel(api_key="secret", fallback_models=("fallback",), retry_delay_seconds=0)

    with pytest.raises(AnalysisModelFailure) as failure:
        model.propose(prompt="fixture", schema={"type": "object"})

    assert failure.value.error_category == "auth_required"
    assert requests == 1


def test_openrouter_adapter_maps_missing_key_and_rate_limit_to_safe_categories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(AnalysisModelFailure) as missing:
        OpenRouterAnalysisModel(api_key=None).propose(prompt="fixture", schema={"type": "object"})
    assert missing.value.error_category == "model_not_configured"

    def rate_limited(_request, timeout: float):  # noqa: ANN001
        del timeout
        raise urllib.error.HTTPError("https://openrouter.test", 429, "too many", {}, BytesIO())

    monkeypatch.setattr("urllib.request.urlopen", rate_limited)
    with pytest.raises(AnalysisModelFailure) as limited:
        OpenRouterAnalysisModel(api_key="secret", retry_delay_seconds=0).propose(
            prompt="fixture", schema={"type": "object"}
        )
    assert limited.value.error_category == "rate_limited"


def test_configured_openrouter_model_reads_ignored_local_env_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('OPENROUTER_API_KEY="local-secret"\n', encoding="utf-8")

    model = configured_openrouter_model(env={}, env_file=env_file)

    assert isinstance(model, OpenRouterAnalysisModel)


def test_configured_opencodex_model_uses_local_proxy_credentials() -> None:
    model = configured_opencodex_model(env={"OPENCODEX_API_KEY": "local-secret"})

    assert isinstance(model, OpenAICompatibleAnalysisModel)
    assert model.models == ("gpt-5.6-luna",)
