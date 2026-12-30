"""Thin wrapper around the OpenAI-compatible client used for DeepSeek."""
from __future__ import annotations

from openai import OpenAI

from config import Settings


def make_client(s: Settings) -> OpenAI:
    return OpenAI(api_key=s.api_key, base_url=s.base_url, timeout=60.0, max_retries=2)


def ask(client: OpenAI, s: Settings, messages: list[dict], tools: list[dict]):
    return client.chat.completions.create(
        model=s.model,
        messages=messages,
        tools=tools,
        tool_choice="auto",
        temperature=0,
    )
