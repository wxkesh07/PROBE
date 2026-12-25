import json
from typing import Any

from app.providers.base import AIProvider, ProviderResult


class MockProvider(AIProvider):
    async def generate(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None) -> ProviderResult:
        del messages
        content = json.dumps({}) if schema else "Mock provider is ready."
        return ProviderResult(content, self.model, 0.0, {"prompt_tokens": 0, "completion_tokens": 0})

    async def check(self) -> bool:
        return True
