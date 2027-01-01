"""Atlas Cloud in the provider list: plain OpenAI-compatible requests, a usage name."""

from __future__ import annotations

import pytest

from phoneagent import server
from phoneagent.core import llm
from phoneagent.usage import _provider

BASE = "https://api.atlascloud.ai/v1"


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


def test_requests_are_plain_chat_completions(sent):
    client = server.make_llm("test-key", BASE, "qwen/qwen3.5-flash")
    client.text("", "hi")
    client.choose("", "hi")
    assert len(sent) == 2
    for call in sent:
        assert call["url"] == BASE + "/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer test-key"
        assert "X-Title" not in call["headers"]
        # an unknown field is a 400 on a gateway, so no reasoning switch goes out
        assert "reasoning" not in call["json"]
        assert "thinking" not in call["json"]


def test_usage_shows_the_provider_name():
    assert _provider(BASE) == "Atlas Cloud"
