"""
tool_router package.

This package exposes the ToolRouter and related client abstractions for routing LLM tool calls
to either a GitHub MCP server or the local filesystem + git.
"""
from .router import ToolRouter
from .settings import RouterConfig
from .schema import ToolCall, ToolResult, ToolError

__all__ = ["ToolRouter", "RouterConfig", "ToolCall", "ToolResult", "ToolError"]
