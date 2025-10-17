from __future__ import annotations
from typing import Any, Iterable
import time
import anyio
from .schema import ToolCall, ToolResult, ToolError, Diagnostics
from .settings import RouterConfig
from .logger import get_logger
from .clients import ToolClient
from .clients.local_fs import LocalFSClient
from .vcs.git_client import GitClient
from .clients.github_mcp import GitHubMCPClient

class ToolRouter:
    """Routes ToolCall requests to the appropriate backend client.

    Access patterns:
        - Import and instantiate once per agent session.
        - Call `route()` with a ToolCall, or `route_name()` with name+kwargs.
        - Optionally retrieve `list_tools()` to advertise to the LLM.

    Thread-safety/concurrency: methods are async-friendly via anyio.
    """
    def __init__(self, config: RouterConfig) -> None:
        self.config = config
        self.logger = get_logger(__name__, json=config.log_json)
        self.clients: dict[str, ToolClient] = {}

        # Register default clients
        self.register_client(LocalFSClient(config.repo_root, read_only=config.read_only))
        self.register_client(GitClient(config.repo_root, read_only=config.read_only))
        self.register_client(GitHubMCPClient(config.github_mcp_command, config.github_token))

        # Aliases (left -> right)
        self.aliases: dict[str, str] = {
            "file.": "fs.",
            "filesystem.": "fs.",
        }

    # ------------------------------------------------------------------
    def register_client(self, client: ToolClient) -> None:
        self.clients[client.namespace] = client

    def list_tools(self) -> list[str]:
        tools: list[str] = []
        for c in self.clients.values():
            tools.extend(list(c.list_tools()))
        return sorted(tools)

    # Convenience: sync wrapper
    def route_name(self, name: str, /, **kwargs: Any) -> ToolResult:
        call = ToolCall(name=name, arguments=kwargs, repo_root=self.config.repo_root, dry_run=self.config.read_only)
        return anyio.run(self.route, call)  # run an async method synchronously

    async def route(self, call: ToolCall) -> ToolResult:
        """Route a ToolCall to the appropriate client and return ToolResult."""
        t0 = time.perf_counter()
        name = self._normalize_name(call.name)
        namespace = name.split(".", 1)[0]

        client = self.clients.get(namespace)
        if not client:
            return ToolResult(
                ok=False,
                error=ToolError(code="UNKNOWN_TOOL", message=f"No client registered for namespace '{namespace}'"),
            )

        try:
            result = await client.invoke(name, call.arguments, dry_run=call.dry_run or self.config.read_only, timeout_s=call.timeout_s or self.config.default_timeout_s)
            duration_ms = int((time.perf_counter() - t0) * 1000)
            return ToolResult(
                ok=True,
                content=result,
                diagnostics=Diagnostics(backend=namespace, tool_id=name, duration_ms=duration_ms),
            )
        except PermissionError as e:
            return ToolResult(ok=False, error=ToolError(code="IO_ERROR", message=str(e)))
        except FileNotFoundError as e:
            return ToolResult(ok=False, error=ToolError(code="IO_ERROR", message=str(e)))
        except ValueError as e:
            return ToolResult(ok=False, error=ToolError(code="INVALID_ARGS", message=str(e)))
        except NotImplementedError as e:
            return ToolResult(ok=False, error=ToolError(code="UNAVAILABLE", message=str(e)))
        except RuntimeError as e:
            # Could be git errors or subprocess failures
            return ToolResult(ok=False, error=ToolError(code="INTERNAL", message=str(e)))
        except Exception as e:
            return ToolResult(ok=False, error=ToolError(code="INTERNAL", message=repr(e)))

    def _normalize_name(self, name: str) -> str:
        for left, right in self.aliases.items():
            if name.startswith(left):
                return name.replace(left, right, 1)
        return name
