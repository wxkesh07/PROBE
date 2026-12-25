from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class ProviderError(RuntimeError):
    """Safe provider failure without request credentials or response dumps."""


@dataclass(frozen=True)
class ProviderResult:
    content: str
    model: str
    latency_ms: float
    usage: dict[str, int] | None = None


class AIProvider(ABC):
    def __init__(self, model: str, timeout: float = 30.0):
        if not model.strip() or not 0 < timeout <= 120:
            raise ValueError("A model and timeout between 0 and 120 seconds are required")
        self.model = model
        self.timeout = timeout

    @abstractmethod
    async def generate(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None) -> ProviderResult:
        raise NotImplementedError

    @abstractmethod
    async def check(self) -> bool:
        raise NotImplementedError
