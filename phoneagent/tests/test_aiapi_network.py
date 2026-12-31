"""AI API (aiapi.network) in the provider list: request fields and usage name."""

from __future__ import annotations

import pytest

from phoneagent import server
from phoneagent.core import llm
from phoneagent.usage import _provider

BASE = "https://api.aiapi.network/v1"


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


def test_every_request_turns_reasoning_off(sent):
    client = server.make_llm("aiapi_test", BASE, "deepseek-v4.1-flash")
    client.text("", "hi")
    client.vision("", "hi", b"png")
    client.choose("", "hi")
    assert len(sent) == 3
    for call in sent:
        assert call["url"] == BASE + "/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer aiapi_test"
        assert call["json"]["reasoning_effort"] == "none"
        assert "reasoning" not in call["json"]
        assert "thinking" not in call["json"]


@pytest.mark.parametrize("base", [
    "https://openrouter.ai/api/v1",
    "https://api.deepseek.com/v1",
    "https://api.trustedrouter.com/v1",
])
def test_other_endpoints_do_not_get_the_field(sent, base):
    server.make_llm("k", base, "m").text("", "hi")
    assert "reasoning_effort" not in sent[0]["json"]


def test_usage_shows_the_provider_name():
    assert _provider(BASE) == "AI API (aiapi.network)"
