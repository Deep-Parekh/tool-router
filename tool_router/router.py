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
        """Register a tool client for a specific namespace.
        
        Args:
            client: The tool client to register. Must have a unique namespace.
        """
        self.clients[client.namespace] = client

    def list_tools(self) -> list[str]:
        """List all available tools from clients that are currently functional."""
        tools: list[str] = []
        for namespace, client in self.clients.items():
            try:
                if self._is_client_available(client):
                    tools.extend(list(client.list_tools()))
            except Exception as e:
                self.logger.debug(f"Client {namespace} unavailable: {e}")
        return sorted(tools)

    def _is_client_available(self, client: ToolClient) -> bool:
        """Check if a client is available and functional."""
        if client.namespace == "github":
            # GitHub MCP client requires internet and proper configuration
            return self._check_github_availability(client)
        elif client.namespace == "git":
            # Git client requires git executable and valid repo
            return self._check_git_availability(client)
        elif client.namespace == "fs":
            # FS client is always available (local filesystem)
            return True
        return False

    def _check_github_availability(self, client: ToolClient) -> bool:
        """Check if GitHub MCP client is available."""
        # For now, GitHub client is not implemented, so it's not available
        return False

    def _check_git_availability(self, client: ToolClient) -> bool:
        """Check if git client is available and repo is valid."""
        try:
            import subprocess
            # Check if git is installed
            result = subprocess.run(["git", "--version"], capture_output=True, text=True)
            if result.returncode != 0:
                return False
            
            # Check if we're in a git repository
            result = subprocess.run(["git", "status"], cwd=self.config.repo_root, capture_output=True, text=True)
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    def route_name(self, name: str, /, **kwargs: Any) -> ToolResult:
        """Convenience method to route a tool call synchronously by name.
        
        Args:
            name: The tool name (e.g., "fs.read_file")
            **kwargs: Tool arguments
            
        Returns:
            ToolResult: The result of the tool execution
        """
        call = ToolCall(name=name, arguments=kwargs, repo_root=self.config.repo_root, dry_run=self.config.read_only)
        return anyio.run(self.route, call)  # run an async method synchronously

    async def route(self, call: ToolCall) -> ToolResult:
        """Route a ToolCall to the appropriate client and return ToolResult.
        
        Args:
            call: The tool call to execute
            
        Returns:
            ToolResult: Success or error result with diagnostics
        """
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
        """Normalize tool names by applying aliases.
        
        Args:
            name: Original tool name
            
        Returns:
            Normalized tool name with aliases applied
        """
        for left, right in self.aliases.items():
            if name.startswith(left):
                return name.replace(left, right, 1)
        return name

    async def close(self) -> None:
        """Close all clients and cleanup resources."""
        for client in self.clients.values():
            await client.close()
