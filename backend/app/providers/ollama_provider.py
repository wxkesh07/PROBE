import time
from typing import Any

import httpx

from app.providers.base import AIProvider, ProviderError, ProviderResult


class OllamaProvider(AIProvider):
    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434", timeout: float = 30):
        super().__init__(model, timeout)
        self.base_url = base_url.rstrip("/")

    async def generate(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None) -> ProviderResult:
        payload: dict[str, Any] = {"model": self.model, "messages": messages, "stream": False}
        if schema:
            payload["format"] = schema
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
            content = data["message"]["content"]
            if not isinstance(content, str):
                raise ProviderError("Ollama returned an invalid response")
            usage = {key: data[key] for key in ("prompt_eval_count", "eval_count") if isinstance(data.get(key), int)}
            return ProviderResult(content, self.model, (time.perf_counter() - start) * 1000, usage or None)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise ProviderError("Ollama provider request failed") from exc

    async def check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.is_success
        except httpx.HTTPError:
            return False
