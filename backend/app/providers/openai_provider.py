import json
import os
import time
from typing import Any

import httpx

from app.providers.base import AIProvider, ProviderError, ProviderResult


class OpenAIProvider(AIProvider):
    def __init__(self, model: str, base_url: str | None = None, api_key: str | None = None, timeout: float = 30):
        super().__init__(model, timeout)
        self.base_url = (base_url or os.getenv("PROBE_OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")

    async def generate(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None) -> ProviderResult:
        if not self.api_key:
            raise ProviderError("OpenAI API key is not configured")
        payload: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": 0.2}
        if schema:
            payload["response_format"] = {"type": "json_schema", "json_schema": {"name": "probe_response", "strict": True, "schema": schema}}
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(f"{self.base_url}/chat/completions", json=payload, headers={"Authorization": f"Bearer {self.api_key}"})
                response.raise_for_status()
                data = response.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise ProviderError("Provider returned an invalid response")
            usage = data.get("usage")
            return ProviderResult(content, self.model, (time.perf_counter() - start) * 1000, usage if isinstance(usage, dict) else None)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ProviderError("OpenAI-compatible provider request failed") from exc

    async def check(self) -> bool:
        if not self.api_key:
            return False
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.get(f"{self.base_url}/models", headers={"Authorization": f"Bearer {self.api_key}"})
                return response.is_success
        except httpx.HTTPError:
            return False
