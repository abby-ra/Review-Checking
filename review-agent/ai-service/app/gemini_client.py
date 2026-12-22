"""Gemini adapter for image-and-text inputs with structured function-call output."""
from __future__ import annotations

import base64
import logging
import os
from collections.abc import Mapping
from typing import Protocol

from google import genai
from google.genai import types

log = logging.getLogger(__name__)

# Rate limits (429) and temporary server errors are retried by the SDK: about 5, 10, 20, 40 s apart.
RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=5, initial_delay=5.0, max_delay=60.0, http_status_codes=[408, 429, 500, 502, 503, 504])


class LLM(Protocol):
    def call_tool(self, *, system: str, content: list[dict], tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int = 8000) -> dict: ...


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


def image_block(b64_png: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64_png}}


class GeminiClient:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set for the AI service")

        self.model = model or os.getenv("GEMINI_MODEL", "gemini-helium")
        self._client = genai.Client(api_key=key, http_options=types.HttpOptions(retry_options=RETRY_OPTIONS))

    def call_tool(self, *, system: str, content: list[dict], tool_name: str,
                  tool_description: str, schema: dict, max_tokens: int = 8000) -> dict:
        parts = []
        for block in content:
            if block.get("type") == "text":
                parts.append(types.Part.from_text(text=block["text"]))
            elif block.get("type") == "image":
                source = block["source"]
                parts.append(types.Part.from_bytes(
                    data=base64.b64decode(source["data"]),
                    mime_type=source["media_type"],
                ))
            else:
                raise ValueError(f"Unsupported Gemini input block type: {block.get('type')}")

        tool = types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name=tool_name,
                description=tool_description,
                parameters_json_schema=schema,
            )
        ])
        for attempt in range(2):
            response = self._client.models.generate_content(
                model=self.model,
                contents=parts,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    tools=[tool],
                    tool_config=types.ToolConfig(
                        function_calling_config=types.FunctionCallingConfig(mode="ANY")
                    ),
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    max_output_tokens=max_tokens,
                    temperature=0,
                ),
            )
            for call in response.function_calls or []:
                if call.name == tool_name:
                    if not isinstance(call.args, Mapping):
                        raise RuntimeError(f"Model returned invalid arguments for '{tool_name}'")
                    return dict(call.args)

            if _finish_reason(response) == "MAX_TOKENS" and attempt == 0:
                log.warning("%s hit max_output_tokens=%s, retrying with more", tool_name, max_tokens)
                max_tokens = min(max_tokens * 2, 32000)
                continue
            raise RuntimeError(
                f"Model returned no '{tool_name}' function call "
                f"(finish_reason={_finish_reason(response) or 'unknown'})"
            )

        raise RuntimeError(f"'{tool_name}' output too long even with max_output_tokens={max_tokens}")


def _finish_reason(response) -> str:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return ""
    reason = getattr(candidates[0], "finish_reason", None)
    if reason is None:
        return ""
    return str(getattr(reason, "name", reason)).upper()
