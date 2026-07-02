from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

from app import config


class LLMClient:
    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.base_url = base_url or config.LLM_BASE_URL
        self.api_key = api_key or config.LLM_API_KEY
        self.model = model or config.LLM_MODEL
        if not self.base_url or not self.api_key or not self.model:
            raise ValueError(
                "LLM configuration is incomplete. Please set LLM_BASE_URL, "
                "LLM_API_KEY and LLM_MODEL in .env."
            )
        self.client = OpenAI(base_url=self.base_url, api_key=self.api_key)

    def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
            )
            content = response.choices[0].message.content
            if content is None:
                raise RuntimeError("LLM returned empty content.")
            return content.strip()
        except Exception as exc:
            print(f"[LLM ERROR] provider={config.LLM_PROVIDER}, model={self.model}: {exc}")
            raise

    def chat_json(self, messages: list[dict], temperature: float = 0.1) -> dict[str, Any]:
        text = self.chat(messages, temperature=temperature)
        cleaned = clean_json_text(text)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            print("[LLM JSON ERROR] Failed to parse model output as JSON.")
            print(cleaned)
            raise ValueError(f"Invalid JSON from LLM: {exc}") from exc


def clean_json_text(text: str) -> str:
    stripped = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL | re.I)
    if fence:
        stripped = fence.group(1).strip()
    if stripped.lower().startswith("json\n"):
        stripped = stripped[5:].strip()
    first = stripped.find("{")
    last = stripped.rfind("}")
    if first >= 0 and last >= first:
        return stripped[first : last + 1]
    return stripped
