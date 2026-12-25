from app.providers.base import AIProvider
from app.providers.mock_provider import MockProvider
from app.providers.ollama_provider import OllamaProvider
from app.providers.openai_provider import OpenAIProvider


def create_provider(name: str, model: str, base_url: str | None = None, timeout: float = 30) -> AIProvider:
    if name == "mock":
        return MockProvider(model, timeout)
    if name == "ollama":
        return OllamaProvider(model, base_url or "http://127.0.0.1:11434", timeout)
    if name in {"openai", "openai-compatible"}:
        return OpenAIProvider(model, base_url, timeout=timeout)
    raise ValueError("Provider must be mock, ollama, or openai-compatible")
