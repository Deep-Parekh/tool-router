from __future__ import annotations
from typing import Iterable, Any
from . import ToolClient

class GitHubMCPClient(ToolClient):
    """Stub for a GitHub MCP client.

    This client is responsible for connecting to a GitHub MCP server (over stdio or websocket)
    and forwarding tool invocations (`github.*`) to it. The actual transport can be implemented
    later using an official MCP Python SDK or a generic JSON-RPC bridge.
    """
    namespace = "github"

    def __init__(self, command: str | None, token: str | None) -> None:
        self.command = command
        self.token = token
        # TODO: initialize transport (subprocess / websocket), authenticate, etc.

    def list_tools(self) -> Iterable[str]:
        # In a real implementation, query the MCP server for advertised tools.
        # For now, expose a minimal static surface so the router can advertise something.
        return [
            "github.search_issues",
            "github.create_pull_request",
            "github.create_issue",
            "github.comment_issue",
        ]

    async def invoke(self, name: str, arguments: dict[str, Any], *, dry_run: bool, timeout_s: float | None) -> dict:
        # TODO: forward to MCP; include token / headers if needed.
        raise NotImplementedError("GitHubMCPClient is not implemented yet.")

    async def close(self) -> None:
        # TODO: shut down subprocess / websocket
        return None
