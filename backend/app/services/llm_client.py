from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional, Tuple
import httpx

from ..config import settings, LLMProvider


def estimate_tokens(text: str) -> int:
    """Rough token count (~4 chars/token) for budget and telemetry tracking."""
    if not text:
        return 0
    return max(1, len(text) // 4)


class LLMClient:
    """Configurable LLM client supporting deterministic local mode, Gemini, and OpenAI-compatible APIs."""

    def __init__(self, provider: Optional[str] = None):
        self.provider = (provider or settings.datapulse_llm_provider or LLMProvider.DETERMINISTIC.value).lower()

    def is_external_enabled(self) -> bool:
        if self.provider == LLMProvider.GEMINI.value:
            return bool(settings.gemini_api_key)
        if self.provider == LLMProvider.OPENAI.value:
            return bool(settings.openai_api_key)
        return False

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> Tuple[Optional[str], int, int, int]:
        """
        Returns (text_or_None, input_tokens, output_tokens, api_calls).
        Returns None when in deterministic mode or if no API key is configured.
        """
        if not self.is_external_enabled():
            return None, 0, 0, 0

        in_tok = estimate_tokens(system_prompt + "\n" + user_prompt)

        try:
            if self.provider == LLMProvider.GEMINI.value:
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
                )
                payload = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": temperature},
                }
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                out_tok = estimate_tokens(text)
                return text, in_tok, out_tok, 1

            if self.provider == LLMProvider.OPENAI.value:
                url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
                headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
                payload = {
                    "model": settings.openai_model,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                }
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                text = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                in_tok = usage.get("prompt_tokens", in_tok)
                out_tok = usage.get("completion_tokens", estimate_tokens(text))
                return text, in_tok, out_tok, 1
        except Exception:
            return None, in_tok, 0, 1

        return None, 0, 0, 0

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> Tuple[Optional[Any], int, int, int]:
        text, in_tok, out_tok, calls = self.generate_text(
            system_prompt + "\nRespond strictly with valid JSON.",
            user_prompt,
            temperature=0.0,
        )
        if not text:
            return None, in_tok, out_tok, calls
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
        try:
            return json.loads(cleaned), in_tok, out_tok, calls
        except json.JSONDecodeError:
            return None, in_tok, out_tok, calls
