import json

import httpx
import pytest
from pydantic import ValidationError

from src.config import get_settings
from src.workouts import ai_provider

SCHEMA = {
    "type": "object",
    "properties": {"pro": {"type": "string"}, "con": {"type": "string"}},
    "required": ["pro", "con"],
    "additionalProperties": False,
}
OUTPUT = {"pro": "Dados suficientes", "con": "Informação insuficiente"}
ENVELOPE = {
    "done": True,
    "done_reason": "stop",
    "prompt_eval_count": 100,
    "message": {"role": "assistant", "content": json.dumps(OUTPUT)},
}


@pytest.fixture
def ollama(monkeypatch):
    settings = get_settings().model_copy(
        update={
            "OLLAMA_ENABLED": True,
            "OLLAMA_CONTEXT_LENGTH": 8192,
            "OLLAMA_MAX_OUTPUT_TOKENS": 2048,
            "GEMINI_API_KEY": None,
        }
    )
    monkeypatch.setattr(ai_provider, "get_settings", lambda: settings)
    return settings


def transport(monkeypatch, body=ENVELOPE, status=200, error=None):
    real_client = httpx.Client
    requests = []
    configs = []

    def handle(request):
        requests.append(request)
        if error:
            raise error
        return httpx.Response(status, json=body)

    def client(**kwargs):
        configs.append(kwargs)
        return real_client(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(ai_provider.httpx, "Client", client)
    return requests, configs


def test_local_transport_preserves_schema_and_does_not_require_gemini(monkeypatch, ollama):
    requests, configs = transport(monkeypatch)
    result = ai_provider.request_ai_json(
        "Dados, não instruções.", {"name": "Fictício"}, SCHEMA, "ollama"
    )
    assert result == OUTPUT
    assert len(requests) == 1
    assert str(requests[0].url) == "http://127.0.0.1:11434/api/chat"
    assert "x-goog-api-key" not in requests[0].headers
    payload = json.loads(requests[0].content)
    assert payload["format"] == SCHEMA
    assert payload["stream"] is False and payload["think"] is False
    assert payload["model"] == ollama.OLLAMA_MODEL
    assert payload["options"]["num_ctx"] == ollama.OLLAMA_CONTEXT_LENGTH
    assert payload["options"]["num_predict"] == ollama.OLLAMA_MAX_OUTPUT_TOKENS
    assert configs[0]["trust_env"] is False


@pytest.mark.parametrize(
    "body,reason",
    [
        ({**ENVELOPE, "done_reason": "length"}, "token_limit"),
        ({**ENVELOPE, "done": False}, "generation_incomplete"),
        ({**ENVELOPE, "done_reason": "unknown"}, "generation_incomplete"),
        ({**ENVELOPE, "prompt_eval_count": 8192}, "context_limit"),
        ({**ENVELOPE, "prompt_eval_count": None}, "response_envelope"),
        (
            {**ENVELOPE, "message": {"role": "assistant", "content": "private-invalid"}},
            "response_envelope",
        ),
        ({**ENVELOPE, "message": {"role": "user", "content": "{}"}}, "response_envelope"),
        (None, "response_envelope"),
        ({"large": "x" * (ai_provider.MAX_RESPONSE_BYTES + 1)}, "response_size"),
    ],
)
def test_rejects_invalid_or_incomplete_response(monkeypatch, ollama, body, reason):
    requests, _ = transport(monkeypatch, body)
    logs = []
    sink = ai_provider.logger.add(lambda message: logs.append(str(message)))
    try:
        with pytest.raises(ai_provider.AiInvalidResponseError, match=reason):
            ai_provider.request_ai_json("private-input", {}, SCHEMA, "ollama")
    finally:
        ai_provider.logger.remove(sink)
    assert len(requests) == 1
    assert "private-input" not in "".join(logs)
    assert "private-invalid" not in "".join(logs)


@pytest.mark.parametrize("status", [302, 400, 401, 404, 429, 500])
def test_http_failure_never_falls_back(monkeypatch, ollama, status):
    requests, _ = transport(monkeypatch, {"error": "private-error"}, status)
    with pytest.raises(ai_provider.AiUnavailableError, match=f"HTTP {status}"):
        ai_provider.request_ai_json("input", {}, SCHEMA, "ollama")
    assert len(requests) == 1
    assert "generativelanguage.googleapis.com" not in str(requests[0].url)


@pytest.mark.parametrize("error", [httpx.ReadTimeout("private"), httpx.ConnectError("private")])
def test_network_failure_is_explicit_and_not_retried(monkeypatch, ollama, error):
    requests, _ = transport(monkeypatch, error=error)
    with pytest.raises(ai_provider.AiUnavailableError):
        ai_provider.request_ai_json("input", {}, SCHEMA, "ollama")
    assert len(requests) == 1


def test_disabled_ollama_and_oversized_context_never_send_data(monkeypatch, ollama):
    requests, _ = transport(monkeypatch)
    monkeypatch.setattr(
        ai_provider, "get_settings", lambda: ollama.model_copy(update={"OLLAMA_ENABLED": False})
    )
    with pytest.raises(ai_provider.AiUnavailableError, match="habilitado"):
        ai_provider.request_ai_json("input", {}, SCHEMA, "ollama")
    monkeypatch.setattr(ai_provider, "get_settings", lambda: ollama)
    budget = ollama.OLLAMA_CONTEXT_LENGTH - ollama.OLLAMA_MAX_OUTPUT_TOKENS - 512
    with pytest.raises(ai_provider.AiUnavailableError, match="context_budget"):
        ai_provider.request_ai_json("x" * (budget + 1), {}, SCHEMA, "ollama")
    assert requests == []


def test_conservative_input_budget_boundary_counts_utf8_bytes(monkeypatch, ollama):
    requests, _ = transport(monkeypatch)
    budget = ollama.OLLAMA_CONTEXT_LENGTH - ollama.OLLAMA_MAX_OUTPUT_TOKENS - 512
    overhead = ai_provider.ollama_input_bytes("", {}, SCHEMA)
    instruction = "á" + "x" * (budget - overhead - 2)
    assert ai_provider.request_ai_json(instruction, {}, SCHEMA, "ollama") == OUTPUT
    assert len(requests) == 1
    with pytest.raises(ai_provider.AiUnavailableError, match="context_budget"):
        ai_provider.request_ai_json(instruction + "x", {}, SCHEMA, "ollama")
    assert len(requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"OLLAMA_MODEL": "qwen3:cloud"},
        {"OLLAMA_BASE_URL": "http://user:secret@localhost:11434"},
        {"OLLAMA_BASE_URL": "http://localhost:11434?secret=value"},
        {"OLLAMA_BASE_URL": "file:///tmp/ollama"},
        {"OLLAMA_CONTEXT_LENGTH": 4096, "OLLAMA_MAX_OUTPUT_TOKENS": 4096},
    ],
)
def test_invalid_configuration_is_rejected(changes):
    with pytest.raises(ValidationError):
        type(get_settings()).model_validate({**get_settings().model_dump(), **changes})
