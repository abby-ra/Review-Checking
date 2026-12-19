import base64
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import gemini_client
from app.gemini_client import GeminiClient, image_block, text_block


def test_gemini_client_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is not set"):
        GeminiClient()


def test_call_tool_sends_text_image_and_forced_function(monkeypatch):
    response = SimpleNamespace(
        function_calls=[SimpleNamespace(name="record_page", args={"title": "GA"})],
        candidates=[],
    )
    generate_content = Mock(return_value=response)
    api_client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **_: api_client)

    client = GeminiClient(api_key="test-key", model="gemini-test")
    png = base64.b64encode(b"png-bytes").decode("ascii")
    result = client.call_tool(
        system="system prompt",
        content=[image_block(png), text_block("Describe this page.")],
        tool_name="record_page",
        tool_description="Record the page.",
        schema={"type": "object", "properties": {"title": {"type": "string"}}},
        max_tokens=12000,
    )

    assert result == {"title": "GA"}
    kwargs = generate_content.call_args.kwargs
    assert kwargs["model"] == "gemini-test"
    assert kwargs["contents"][0].inline_data.data == b"png-bytes"
    assert kwargs["contents"][0].inline_data.mime_type == "image/png"
    assert kwargs["contents"][1].text == "Describe this page."
    assert kwargs["config"].system_instruction == "system prompt"
    assert kwargs["config"].tool_config.function_calling_config.mode == "ANY"
    assert kwargs["config"].max_output_tokens == 12000


def test_call_tool_retries_when_output_limit_is_reached(monkeypatch):
    truncated = SimpleNamespace(
        function_calls=[],
        candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
    )
    complete = SimpleNamespace(
        function_calls=[SimpleNamespace(name="record", args={"ok": True})],
        candidates=[],
    )
    generate_content = Mock(side_effect=[truncated, complete])
    api_client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **_: api_client)

    client = GeminiClient(api_key="test-key")
    assert client.call_tool(
        system="system",
        content=[text_block("input")],
        tool_name="record",
        tool_description="Record output.",
        schema={"type": "object"},
        max_tokens=8000,
    ) == {"ok": True}

    assert [call.kwargs["config"].max_output_tokens for call in generate_content.call_args_list] == [8000, 16000]


def test_call_tool_fails_if_expected_function_is_missing(monkeypatch):
    response = SimpleNamespace(function_calls=[], candidates=[])
    api_client = SimpleNamespace(models=SimpleNamespace(generate_content=Mock(return_value=response)))
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **_: api_client)

    client = GeminiClient(api_key="test-key")
    with pytest.raises(RuntimeError, match="no 'record' function call"):
        client.call_tool(
            system="system",
            content=[text_block("input")],
            tool_name="record",
            tool_description="Record output.",
            schema={"type": "object"},
        )
