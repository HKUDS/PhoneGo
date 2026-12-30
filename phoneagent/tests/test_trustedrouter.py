"""TrustedRouter in the provider list: headers, usage name, and whose key it gets."""

from __future__ import annotations

import pytest
import requests

from phoneagent import server
from phoneagent.core import llm
from phoneagent.usage import _provider

BASE = "https://api.trustedrouter.com/v1"


class _Reply:
    status_code = 200
    text = ""

    def json(self) -> dict:
        return {"choices": [{"message": {"content": "ok"}}]}


@pytest.fixture
def sent(monkeypatch):
    calls: list[dict] = []

    def post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return _Reply()

    monkeypatch.setattr(llm.requests, "post", post)
    return calls


def test_requests_name_the_app_and_carry_no_reasoning_field(sent):
    client = server.make_llm("sk-tr-v1-test", BASE, "qwen/qwen3-vl-32b-instruct")
    client.text("", "hi")
    client.choose("", "hi")
    assert len(sent) == 2
    for call in sent:
        assert call["url"] == BASE + "/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer sk-tr-v1-test"
        assert call["headers"]["X-Title"] == "PhoneGo"
        assert "reasoning" not in call["json"]


@pytest.mark.parametrize("base", [
    "https://openrouter.ai/api/v1",
    "https://api.trustedrouter.com.example.org/v1",
])
def test_other_endpoints_do_not_get_the_app_name(sent, base):
    server.make_llm("k", base, "m").text("", "hi")
    assert "X-Title" not in sent[0]["headers"]


def test_usage_shows_the_provider_name():
    assert _provider(BASE) == "TrustedRouter"


@pytest.mark.parametrize("base,key", [
    (BASE, None),
    ("https://openrouter.ai/api/v1", "saved-key"),
])
def test_connection_test_keeps_the_saved_key_on_its_own_endpoint(monkeypatch, base, key):
    used = []

    def fake(api_key, api_base, model, vision_model=""):
        used.append((api_key, api_base))
        return llm.MockLLM(text_responses=["可用"])

    monkeypatch.setattr(server, "make_llm", fake)
    config = server.ServerConfig(device_factory=lambda: None, llm_factory=lambda: None)
    config.llm_api_key = "saved-key"
    config.llm_api_base = "https://openrouter.ai/api/v1"
    httpd = server.start_server(0, config)
    try:
        body = requests.post(
            f"http://127.0.0.1:{httpd.server_address[1]}/test-llm",
            json={"api_key": "", "api_base": base, "model": "m"}, timeout=5,
        ).json()
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert body["ok"] is (key is not None)
    assert used == ([(key, base)] if key else [])
