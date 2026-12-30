"""Shared chat-completions handling for routing, screenshots, and tool calls."""

from unittest.mock import Mock

import pytest

from phoneagent.core.llm import LLMError, OpenAICompatClient


@pytest.fixture
def post(monkeypatch):
    request = Mock()
    request.return_value.status_code = 200
    monkeypatch.setattr("phoneagent.core.llm.requests.post", request)
    return request


@pytest.mark.parametrize("method", ["text", "choose"])
@pytest.mark.parametrize("body", [
    {"choices": None},
    {"choices": [{"message": None}]},
])
def test_malformed_message_is_a_protocol_error(post, method, body):
    post.return_value.json.return_value = body
    client = OpenAICompatClient()
    with pytest.raises(LLMError, match="unexpected response shape"):
        getattr(client, method)("", "hi")


@pytest.mark.parametrize("method", ["text", "choose"])
def test_error_takes_precedence_over_choices_without_echoing_the_body(post, method):
    post.return_value.json.return_value = {
        "error": {"message": "rejected private-key"},
        "choices": [{"message": {"content": "not a successful reply"}}],
    }
    with pytest.raises(LLMError, match="provider returned an error") as error:
        getattr(OpenAICompatClient(), method)("", "hi")
    assert "private-key" not in str(error.value)


def test_full_endpoint_and_usage_are_shared_by_all_three_paths(post):
    endpoint = "https://example.org/tenant/v1/chat/completions"
    usage = []
    client = OpenAICompatClient(api_base=endpoint + "//",
                                usage_sink=lambda p, c: usage.append((p, c)))
    post.return_value.json.return_value = {
        "choices": [{"message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 8, "completion_tokens": 2},
    }
    assert client.text("", "hi") == "ok"
    assert client.vision("", "hi", b"png") == "ok"
    assert client.choose("", "hi").text == "ok"
    assert [call.args[0] for call in post.call_args_list] == [endpoint] * 3
    assert usage == [(8, 2)] * 3
