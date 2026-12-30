"""MartLLM in the provider list: headers and the usage name."""

from __future__ import annotations

import pytest

from phoneagent import server
from phoneagent.core import llm
from phoneagent.usage import _provider

BASE = "https://api.martllm.com/v1"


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
    client = server.make_llm("mart_test", BASE, "qwen/qwen3-vl-235b-a22b-instruct")
    client.text("", "hi")
    client.choose("", "hi")
    assert len(sent) == 2
    for call in sent:
        assert call["url"] == BASE + "/chat/completions"
        assert call["headers"]["Authorization"] == "Bearer mart_test"
        assert call["headers"]["X-Title"] == "PhoneGo"
        assert "reasoning" not in call["json"]


@pytest.mark.parametrize("base", [
    "https://openrouter.ai/api/v1",
    "https://api.martllm.com.example.org/v1",
])
def test_other_endpoints_do_not_get_the_app_name(sent, base):
    server.make_llm("k", base, "m").text("", "hi")
    assert "X-Title" not in sent[0]["headers"]


def test_usage_shows_the_provider_name():
    assert _provider(BASE) == "MartLLM"
