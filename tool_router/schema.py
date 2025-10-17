from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field
import time
import uuid

class ToolCall(BaseModel):
    """A request to run a tool.

    Attributes:
        id: Caller-provided id or auto-generated UUIDv4.
        name: Fully-qualified tool name (e.g., 'fs.read_file', 'git.commit', 'github.search_issues').
        arguments: JSON-serializable dict of tool arguments.
        repo_root: Filesystem sandbox root.
        dry_run: If True, suppress side effects.
        timeout_s: Per-call timeout budget.
        idempotency_key: Optional id for safe retries.
        context: Arbitrary context (session_id, request_id, user_id, etc.).
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    repo_root: str | None = None
    dry_run: bool = False
    timeout_s: float | None = None
    idempotency_key: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)

class ToolError(BaseModel):
    code: Literal[
        "UNKNOWN_TOOL",
        "INVALID_ARGS",
        "IO_ERROR",
        "OUT_OF_SANDBOX",
        "GIT_ERROR",
        "MCP_ERROR",
        "UNAVAILABLE",
        "TIMEOUT",
        "INTERNAL",
    ]
    message: str
    details: dict[str, Any] | None = None

class Diagnostics(BaseModel):
    backend: str
    tool_id: str
    duration_ms: int
    version: str = "0.1.0"

class ToolResult(BaseModel):
    ok: bool
    content: Any = None
    files_changed: list[str] = Field(default_factory=list)
    error: ToolError | None = None
    diagnostics: Diagnostics | None = None
