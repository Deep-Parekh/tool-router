from __future__ import annotations
from typing import Any, Iterable
import time
import anyio
import traceback
from .schema import ToolCall, ToolResult, ToolError, Diagnostics
from .settings import RouterConfig
from .logger import get_logger, get_performance_tracker, get_audit_logger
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
        self.logger = get_logger(__name__, json=config.log_json, level=config.log_level)
        self.performance_tracker = get_performance_tracker(self.logger)
        self.audit_logger = get_audit_logger(self.logger)
        self.clients: dict[str, ToolClient] = {}

        # Log router initialization
        self.logger.info(
            "router_initialized",
            repo_root=config.repo_root,
            read_only=config.read_only,
            log_level=config.log_level,
            audit_enabled=config.enable_audit_logging,
            metrics_enabled=config.enable_performance_metrics
        )

        # Register default clients
        self.register_client(LocalFSClient(config.repo_root, read_only=config.read_only))
        self.register_client(GitClient(config.repo_root, read_only=config.read_only))
        self.register_client(GitHubMCPClient(config.github_mcp_command, config.github_token))

        # Aliases (left -> right)
        self.aliases: dict[str, str] = {
            "file.": "fs.",
            "filesystem.": "fs.",
        }
        
        self.logger.info("router_clients_registered", client_count=len(self.clients))

    # ------------------------------------------------------------------
    def register_client(self, client: ToolClient) -> None:
        """Register a tool client for a specific namespace.
        
        Args:
            client: The tool client to register. Must have a unique namespace.
        """
        self.clients[client.namespace] = client
        self.logger.info("client_registered", namespace=client.namespace, client_type=type(client).__name__)

    def list_tools(self) -> list[str]:
        """List all available tools from clients that are currently functional."""
        tools: list[str] = []
        unavailable_clients = []
        
        for namespace, client in self.clients.items():
            try:
                if self._is_client_available(client):
                    client_tools = list(client.list_tools())
                    tools.extend(client_tools)
                    self.logger.debug("client_tools_listed", namespace=namespace, tool_count=len(client_tools))
                else:
                    unavailable_clients.append(namespace)
            except Exception as e:
                self.logger.warning("client_unavailable", namespace=namespace, error=str(e))
                unavailable_clients.append(namespace)
        
        if unavailable_clients:
            self.logger.info("unavailable_clients", clients=unavailable_clients)
        
        self.logger.info("tools_listed", total_tools=len(tools), available_clients=len(self.clients) - len(unavailable_clients))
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
        # Start performance tracking
        correlation_id = None
        if self.config.enable_performance_metrics:
            correlation_id = self.performance_tracker.start_timer(
                "tool_call",
                tool_name=call.name,
                dry_run=call.dry_run or self.config.read_only
            )
        
        # Audit logging
        if self.config.enable_audit_logging:
            audit_correlation_id = self.audit_logger.log_tool_call(
                call.name,
                call.arguments,
                user_context={"repo_root": self.config.repo_root, "read_only": self.config.read_only}
            )
        
        t0 = time.perf_counter()
        name = self._normalize_name(call.name)
        namespace = name.split(".", 1)[0]

        self.logger.info(
            "tool_call_started",
            tool_name=name,
            namespace=namespace,
            dry_run=call.dry_run or self.config.read_only,
            correlation_id=correlation_id
        )

        client = self.clients.get(namespace)
        if not client:
            error_msg = f"No client registered for namespace '{namespace}'"
            self.logger.error("unknown_namespace", namespace=namespace, available_namespaces=list(self.clients.keys()))
            
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="unknown_namespace")
            
            return ToolResult(
                ok=False,
                error=ToolError(code="UNKNOWN_TOOL", message=error_msg),
            )

        try:
            result = await client.invoke(
                name, 
                call.arguments, 
                dry_run=call.dry_run or self.config.read_only, 
                timeout_s=call.timeout_s or self.config.default_timeout_s
            )
            
            duration_ms = int((time.perf_counter() - t0) * 1000)
            
            self.logger.info(
                "tool_call_success",
                tool_name=name,
                namespace=namespace,
                duration_ms=duration_ms,
                correlation_id=correlation_id
            )
            
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=True)
            
            return ToolResult(
                ok=True,
                content=result,
                diagnostics=Diagnostics(backend=namespace, tool_id=name, duration_ms=duration_ms),
            )
            
        except PermissionError as e:
            self.logger.error("permission_error", tool_name=name, error=str(e), traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="permission_error")
            return ToolResult(ok=False, error=ToolError(code="IO_ERROR", message=str(e)))
            
        except FileNotFoundError as e:
            self.logger.error("file_not_found", tool_name=name, error=str(e), traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="file_not_found")
            return ToolResult(ok=False, error=ToolError(code="IO_ERROR", message=str(e)))
            
        except ValueError as e:
            self.logger.error("invalid_arguments", tool_name=name, error=str(e), arguments=call.arguments, traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="invalid_arguments")
            return ToolResult(ok=False, error=ToolError(code="INVALID_ARGS", message=str(e)))
            
        except NotImplementedError as e:
            self.logger.error("not_implemented", tool_name=name, error=str(e), traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="not_implemented")
            return ToolResult(ok=False, error=ToolError(code="UNAVAILABLE", message=str(e)))
            
        except RuntimeError as e:
            # Could be git errors or subprocess failures
            self.logger.error("runtime_error", tool_name=name, error=str(e), traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="runtime_error")
            return ToolResult(ok=False, error=ToolError(code="INTERNAL", message=str(e)))
            
        except Exception as e:
            self.logger.error("unexpected_error", tool_name=name, error=repr(e), traceback=traceback.format_exc())
            if correlation_id:
                self.performance_tracker.end_timer(correlation_id, success=False, error="unexpected_error")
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
        self.logger.info("router_closing", client_count=len(self.clients))
        
        for namespace, client in self.clients.items():
            try:
                await client.close()
                self.logger.debug("client_closed", namespace=namespace)
            except Exception as e:
                self.logger.error("client_close_error", namespace=namespace, error=str(e))
        
        self.logger.info("router_closed")
