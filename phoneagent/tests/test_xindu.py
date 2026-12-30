"""The opt-in Xindu preset uses the existing chat-completions client."""

from unittest.mock import patch

import pytest

from phoneagent import server
from phoneagent.core.llm import LLMError
from phoneagent.usage import _provider

BASE = "https://xindu.xyz/v1"
MODEL = "gpt-6.3-astra"


@pytest.mark.parametrize("key", ["", "  ", "EMPTY"])
def test_xindu_requires_a_key_before_sending_a_request(key):
    with patch("phoneagent.core.llm.requests.post") as post:
        with pytest.raises(LLMError, match="API key"):
            server.make_llm(key, BASE, MODEL).text("", "hi")
        post.assert_not_called()


def test_xindu_uses_bearer_auth_and_accepts_a_tool_call_without_text():
    with patch("phoneagent.core.llm.requests.post") as post:
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"choices": [{"message": {
            "content": None,
            "tool_calls": [{"function": {"name": "finish", "arguments": "{}"}}],
        }}]}
        client = server.make_llm("test-key", BASE, MODEL)
        choice = client.choose("", "hi", image_png=b"png",
                               tools=[{"type": "function", "function": {"name": "finish"}}])

    assert choice.call.name == "finish"
    post.assert_called_once()
    assert post.call_args.args[0] == BASE + "/chat/completions"
    request = post.call_args.kwargs
    assert request["headers"]["Authorization"] == "Bearer test-key"
    assert "X-Title" not in request["headers"]
    assert request["json"]["model"] == MODEL
    assert "reasoning" not in request["json"]
    assert request["json"]["messages"][-1]["content"][1]["type"] == "image_url"


def test_usage_recognizes_the_exact_host():
    assert _provider(BASE) == "Xindu"
    assert _provider("https://xindu.xyz.example.org/v1") != "Xindu"
