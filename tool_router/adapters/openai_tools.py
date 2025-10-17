from __future__ import annotations
from typing import Any, Iterable
from ..schema import ToolCall

def openai_tool_specs() -> list[dict[str, Any]]:
    """Return OpenAI-style tool specs for first-party tools we implement.

    These specs can be provided to models that support tool calling. They purposefully
    exclude `github.*` (delegated to MCP) and focus on `fs.*` and `git.*`.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "fs.read_file",
                "description": "Read a text file from the repository sandbox.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path relative to repo root."},
                        "encoding": {"type": "string", "default": "utf-8"},
                        "max_bytes": {"type": "integer", "nullable": True},
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "fs.write_file",
                "description": "Write a text file within the repository sandbox.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                        "encoding": {"type": "string", "default": "utf-8"},
                        "create_dirs": {"type": "boolean", "default": True},
                        "mode": {"type": "integer", "default": 420},
                    },
                    "required": ["path", "content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "git.commit",
                "description": "Create a local git commit with staged changes.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "message": {"type": "string"},
                        "signoff": {"type": "boolean", "default": False},
                        "allow_empty": {"type": "boolean", "default": False},
                    },
                    "required": ["message"],
                },
            },
        },
    ]

def from_openai_call(name: str, arguments_json: str) -> ToolCall:
    """Convert an OpenAI tool call to a canonical ToolCall object."""
    import json
    return ToolCall(name=name, arguments=json.loads(arguments_json))

def to_openai_response(result: dict[str, Any]) -> dict[str, Any]:
    """Convert a ToolResult.content payload to a JSONable dict for LLM tool outputs."""
    return result
