# Quickstart — Tool Router

This guide walks you through installing, configuring, and using the **Tool Router** as both a
library and a CLI. The Tool Router routes LLM tool calls to either **local tools** (`fs.*`, `git.*`)
or a **GitHub MCP server** (`github.*`, stubbed for now).

---

## 1) Prerequisites

- **Python** 3.11+
- **uv** (package/venv manager). Install with:
  ```bash
  # macOS/Linux
  curl -LsSf https://astral.sh/uv/install.sh | sh

  # Windows (PowerShell)
  irm https://astral.sh/uv/install.ps1 | iex
  ```
- **git** available on your system `PATH`

> Optional: a GitHub MCP server and token for `github.*` tools (client is currently a stub).

---

## 2) Install & run

```bash
# From the repository root
uv venv && uv sync

# List the tools exposed by the router
uv run tool-router tools
```

Expected output (example):
```json
[
  "fs.apply_patch",
  "fs.delete",
  "fs.ensure_dir",
  "fs.list_dir",
  "fs.read_file",
  "fs.stat",
  "fs.write_file",
  "git.add",
  "git.branch",
  "git.checkout",
  "git.commit",
  "git.push",
  "git.status",
  "github.comment_issue",
  "github.create_issue",
  "github.create_pull_request",
  "github.search_issues"
]
```

---

## 3) Configuration

The router reads configuration from explicit args (preferred) or environment variables:

- `TR_REPO_ROOT` — absolute/relative path to your repository root (default: current dir)
- `TR_GITHUB_TOKEN` — GitHub token for MCP (if needed later)
- `TR_GITHUB_MCP_CMD` — command/executable to run the GitHub MCP server
- `TR_READ_ONLY` — if truthy, block mutations (write/delete/git commit/push)
- `TR_LOG_JSON` — if truthy, print JSON logs instead of rich text
- `TR_DEFAULT_TIMEOUT_S` — default timeout seconds per tool call (float, default 60)

Example:
```bash
export TR_REPO_ROOT=$PWD
export TR_LOG_JSON=1
```

---

## 4) Common CLI flows

> All paths are sandboxed under `repo_root`. Traversals outside the repo are denied.

**List directory**
```bash
uv run tool-router call fs.list_dir --args '{"path":"."}'
```

**Read a file**
```bash
uv run tool-router call fs.read_file --args '{"path":"README.md"}'
```

**Write a file (dry-run first)**
```bash
uv run tool-router call fs.write_file --args '{"path":"docs/demo.txt","content":"hello"}' --dry_run
uv run tool-router call fs.write_file --args '{"path":"docs/demo.txt","content":"hello"}'
```

**Stage & commit**
```bash
uv run tool-router call git.add --args '{"paths":["docs/demo.txt"]}'
uv run tool-router call git.commit --args '{"message":"docs: add demo"}'
```

**Branch / checkout / push**
```bash
uv run tool-router call git.branch --args '{"list_only": true}'
uv run tool-router call git.checkout --args '{"name":"feat/try-router","create":true}'
uv run tool-router call git.push --args '{"remote":"origin","branch":"feat/try-router"}'
```

---

## 5) Library usage (Python)

```python
import anyio
from tool_router.router import ToolRouter
from tool_router.settings import RouterConfig
from tool_router.schema import ToolCall

router = ToolRouter(RouterConfig(repo_root="."))

async def main():
    # Generic route
    res = await router.route(ToolCall(name="fs.read_file", arguments={"path": "pyproject.toml"}))
    print(res)

    # Convenience wrapper (sync)
    res2 = router.route_name("git.status")
    print(res2.content["status"])

anyio.run(main)
```

---

## 6) LLM tools (OpenAI‑style function calling)

Expose `fs.*` and `git.*` capabilities to your LLM using our adapter:

```python
from tool_router.adapters.openai_tools import openai_tool_specs, from_openai_call
from tool_router.router import ToolRouter
from tool_router.settings import RouterConfig

specs = openai_tool_specs()  # pass to your model as `tools=`
router = ToolRouter(RouterConfig(repo_root="."))

# When the model returns a tool call:
tool_call = from_openai_call("fs.read_file", '{"path":"README.md"}')
result = await router.route(tool_call)  # async
```

> `github.*` is handled by the `GitHubMCPClient` (transport TBD). The names are present for
> discovery but will return `UNAVAILABLE` until the MCP transport is implemented.

---

## 7) Tests

```bash
uv run -m pytest -q
```

---

## 8) Troubleshooting

- **git not found**: ensure `git` is installed and on `PATH`.
- **OUT_OF_SANDBOX**: only paths under `repo_root` are allowed—check your relative paths.
- **Read‑only policy**: if `TR_READ_ONLY=1`, writes/commits are blocked or return `dry_run` previews.
- **Non‑UTF‑8 files**: `fs.read_file` returns raw bytes when decoding fails.

---

*Last updated: 2025‑10‑17*
