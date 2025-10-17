from __future__ import annotations
from dataclasses import dataclass

@dataclass(slots=True)
class ToolRouterException(Exception):
    code: str
    message: str
    details: dict | None = None

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"
