"""BF16.ai provider integration: reasoning switch, vision/tools, usage name, and CLI/test-llm key isolation."""

from __future__ import annotations

import time

import pytest
import requests

from phoneagent import server
from phoneagent.core import llm
from phoneagent.usage import _provider, record, summary

BASE = server.BF16_API_BASE
DEFAULT_MODEL = server.BF16_DEFAULT_MODEL
SAMPLE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


class _Reply:
    def __init__(self, payload: dict | None = None) -> None:
        self.status_code = 200
        self.text = ""
        self._payload = payload or {"choices": [{"message": {"content": "ok"}}]}

    def json(self) -> dict:
        return self._payload


@pytest.fixture
def sent(monkeypatch):
    calls: list[dict] = []

    def post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return _Reply()

    monkeypatch.setattr(llm.requests, "post", post)
    return calls


def test_bf16_requests_disable_reasoning_via_reasoning_effort(sent):
    client = server.make_llm("sk-bf16-v1-test", BASE, DEFAULT_MODEL)
    client.text("sys", "hi")
    client.vision("sys", "see screen", SAMPLE_PNG)
    client.choose("sys", "act", image_png=SAMPLE_PNG)

    assert len(sent) == 3
    for call in sent:
        assert call["url"] == BASE + "/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer sk-bf16-v1-test"
        assert call["headers"]["Content-Type"] == "application/json"
        assert "X-Title" not in call["headers"]
        assert call["json"]["model"] == DEFAULT_MODEL
        assert call["json"]["reasoning_effort"] == "off"
        assert "reasoning" not in call["json"]
        assert "thinking" not in call["json"]

    # Vision and choose calls attach screenshots as base64 data URIs.
    for call in sent[1:]:
        user_content = call["json"]["messages"][-1]["content"]
        assert isinstance(user_content, list)
        assert user_content[1]["type"] == "image_url"
        assert user_content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_bf16_tool_call_response_is_parsed(monkeypatch):
    calls: list[dict] = []

    def post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return _Reply(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "function": {
                                        "name": "tap_text",
                                        "arguments": '{"label": "Wi-Fi"}',
                                    }
                                }
                            ],
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(llm.requests, "post", post)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "tap_text",
                "description": "Tap a labelled element",
                "parameters": {
                    "type": "object",
                    "properties": {"label": {"type": "string"}},
                    "required": ["label"],
                },
            },
        }
    ]
    client = server.make_llm("sk-bf16-v1-test", BASE, DEFAULT_MODEL)
    choice = client.choose("sys", "open wifi", image_png=SAMPLE_PNG, tools=tools)

    assert choice.call is not None
    assert choice.call.name == "tap_text"
    assert choice.call.arguments == {"label": "Wi-Fi"}
    assert calls[0]["json"]["tools"] == tools
    assert calls[0]["json"]["tool_choice"] == "auto"
    assert calls[0]["json"]["reasoning_effort"] == "off"


def test_bf16_host_matching_is_case_insensitive_and_respects_flag(sent):
    upper = server.make_llm("sk-bf16-v1-test", "https://API.BF16.AI/v1/", DEFAULT_MODEL)
    upper.text("", "hi")
    assert sent[0]["json"]["reasoning_effort"] == "off"

    raw = llm.OpenAICompatClient(
        api_key="sk-bf16-v1-test",
        api_base=BASE,
        model=DEFAULT_MODEL,
        disable_reasoning=False,
    )
    raw.text("", "hi")
    assert "reasoning_effort" not in sent[1]["json"]


@pytest.mark.parametrize(
    "base",
    [
        "https://api.bf16.ai.example.org/v1",
        "https://openrouter.ai/api/v1",
        "https://api.deepseek.com/v1",
        "https://api.trustedrouter.com/v1",
        "https://api.openai.com/v1",
    ],
)
def test_other_endpoints_do_not_get_bf16_reasoning_effort(sent, base):
    server.make_llm("k", base, "m").text("", "hi")
    assert "reasoning_effort" not in sent[0]["json"]


def test_existing_provider_reasoning_switches_are_unchanged(sent):
    server.make_llm("sk-or-v1-test", "https://openrouter.ai/api/v1", "qwen/qwen3.8-flash").text("", "hi")
    server.make_llm("sk-ds-test", "https://api.deepseek.com/v1", "deepseek-chat").text("", "hi")

    assert sent[0]["json"]["reasoning"] == {"enabled": False}
    assert "reasoning_effort" not in sent[0]["json"]
    assert sent[1]["json"]["thinking"] == {"type": "disabled"}
    assert "reasoning_effort" not in sent[1]["json"]


@pytest.mark.parametrize(
    "base",
    [
        BASE,
        "https://API.BF16.AI/v1/",
        "https://api.bf16.ai:443/v1",
    ],
)
def test_usage_shows_bf16_provider_name(base):
    assert _provider(base) == "BF16.ai"


def test_usage_summary_groups_bf16_calls(tmp_path):
    path = str(tmp_path / "usage.jsonl")
    now = time.time()
    record(path, DEFAULT_MODEL, BASE, 120, 30, kind="vision", when=now)
    data = summary(path, days=7, now=now)
    by_provider = {item["provider"]: item["total"] for item in data["by_provider"]}
    assert by_provider["BF16.ai"] == 150


def test_cli_llm_resolution_supports_bf16_env_and_key_isolation():
    # BF16_API_KEY alone selects BF16.ai base URL and vision-capable default model.
    assert server._resolve_cli_llm("", "", "", {"BF16_API_KEY": "sk-bf16-v1-env"}) == (
        "sk-bf16-v1-env",
        BASE,
        DEFAULT_MODEL,
    )

    # OpenRouter stays the default when both env vars are set and no base is given.
    assert server._resolve_cli_llm(
        "",
        "",
        "",
        {"OPENROUTER_API_KEY": "sk-or-v1-env", "BF16_API_KEY": "sk-bf16-v1-env"},
    ) == (
        "sk-or-v1-env",
        "https://openrouter.ai/api/v1",
        "qwen/qwen3.8-flash",
    )

    # Passing --api-base https://api.bf16.ai/v1 picks BF16_API_KEY, never OPENROUTER_API_KEY.
    assert server._resolve_cli_llm(
        "",
        BASE,
        "",
        {"OPENROUTER_API_KEY": "sk-or-v1-env", "BF16_API_KEY": "sk-bf16-v1-env"},
    ) == (
        "sk-bf16-v1-env",
        BASE,
        DEFAULT_MODEL,
    )
    assert server._resolve_cli_llm(
        "",
        BASE,
        "",
        {"OPENROUTER_API_KEY": "sk-or-v1-env"},
    ) == (
        "",
        BASE,
        DEFAULT_MODEL,
    )

    # A sk-bf16-v1 key passed via --api-key without --api-base routes to BF16.ai.
    assert server._resolve_cli_llm("sk-bf16-v1-cli", "", "", {}) == (
        "sk-bf16-v1-cli",
        BASE,
        DEFAULT_MODEL,
    )

    # Explicit custom model is preserved.
    assert server._resolve_cli_llm(
        "",
        "",
        "qwen/qwen4-35b-a3b-uncensored",
        {"BF16_API_KEY": "sk-bf16-v1-env"},
    ) == (
        "sk-bf16-v1-env",
        BASE,
        "qwen/qwen4-35b-a3b-uncensored",
    )


@pytest.mark.parametrize(
    "api_key,expected_ok",
    [
        ("", False),
        ("sk-bf16-v1-live-test", True),
    ],
)
def test_connection_test_isolates_saved_key_for_bf16(monkeypatch, api_key, expected_ok):
    used = []

    def fake(key, api_base, model, vision_model=""):
        used.append((key, api_base, model))
        return llm.MockLLM(text_responses=["可用"])

    monkeypatch.setattr(server, "make_llm", fake)
    config = server.ServerConfig(device_factory=lambda: None, llm_factory=lambda: None)
    config.llm_api_key = "sk-or-v1-saved"
    config.llm_api_base = "https://openrouter.ai/api/v1"
    httpd = server.start_server(0, config)
    try:
        body = requests.post(
            f"http://127.0.0.1:{httpd.server_address[1]}/test-llm",
            json={"api_key": api_key, "api_base": BASE, "model": DEFAULT_MODEL},
            timeout=5,
        ).json()
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert body["ok"] is expected_ok
    assert used == ([(api_key, BASE, DEFAULT_MODEL)] if expected_ok else [])
