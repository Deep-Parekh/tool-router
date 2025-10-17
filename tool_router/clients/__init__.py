from __future__ import annotations
from typing import Protocol, Iterable, Any

class ToolClient(Protocol):
    """Backend protocol for a group of tools (fs.*, git.*, github.*)."""
    namespace: str  # e.g., "fs", "git", "github"

    def list_tools(self) -> Iterable[str]:
        """Return fully-qualified tool names this client can serve."""
        ...

    async def invoke(self, name: str, arguments: dict[str, Any], *, dry_run: bool, timeout_s: float | None) -> dict:
        """Invoke the tool and return a JSON-serializable result payload.

        Should raise exceptions for error conditions; router will convert to ToolError.
        """
        ...

    async def close(self) -> None:
        """Release any resources (e.g., subprocess handles)."""
        ...
