from __future__ import annotations
from pydantic import BaseModel, Field
import os

class RouterConfig(BaseModel):
    """Configuration for the ToolRouter.

    Load precedence: explicit args > environment variables > defaults.
    """
    repo_root: str = Field(default_factory=lambda: os.getenv("TR_REPO_ROOT", os.getcwd()))
    github_token: str | None = Field(default_factory=lambda: os.getenv("TR_GITHUB_TOKEN"))
    github_mcp_command: str | None = Field(default_factory=lambda: os.getenv("TR_GITHUB_MCP_CMD"))
    read_only: bool = Field(default_factory=lambda: os.getenv("TR_READ_ONLY", "false").lower() in {"1", "true", "yes"})
    log_json: bool = Field(default_factory=lambda: os.getenv("TR_LOG_JSON", "false").lower() in {"1", "true", "yes"})
    log_level: str = Field(default_factory=lambda: os.getenv("TR_LOG_LEVEL", "INFO").upper())
    enable_audit_logging: bool = Field(default_factory=lambda: os.getenv("TR_ENABLE_AUDIT", "true").lower() in {"1", "true", "yes"})
    enable_performance_metrics: bool = Field(default_factory=lambda: os.getenv("TR_ENABLE_METRICS", "true").lower() in {"1", "true", "yes"})
    default_timeout_s: float = Field(default_factory=lambda: float(os.getenv("TR_DEFAULT_TIMEOUT_S", "60")))
