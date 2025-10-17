# System Integration — Planner, LLM, Orchestrator ↔ Tool Router

This document explains how other components in your system use the **Tool Router**. See
`docs/final_project_arch.png` for the high‑level context.

---

## Roles at a glance

- **Planner**: decomposes a user goal into steps and chooses tools.
- **LLM**: proposes specific tool calls (function calling) and interprets results.
- **Orchestrator**: executes tool calls, applies guardrails, manages retries and state.
- **Tool Router**: resolves `fs.*`, `git.*`, and `github.*` calls to the correct backend and enforces
  the repository sandbox.

---

## Typical sequences

### A) Read–Modify–Commit
1. **Planner** asks the **LLM** to read a file (provide `fs.read_file` arguments).
2. **Orchestrator** calls `ToolRouter.route()` with `fs.read_file`.
3. **LLM** produces a patch; **Orchestrator** writes it via `fs.write_file`.
4. **Orchestrator** stages and commits via `git.add` + `git.commit` (message from LLM or policy).
5. Optionally, open a PR using `github.create_pull_request` via the **GitHub MCP** backend.

### B) Triage an Issue → Branch & Fix
1. **Planner/LLM** queries issues via `github.search_issues` (MCP).
2. Create a working branch: `git.branch` (or `git.checkout --create`).  
3. Apply edits → `git.add` → `git.commit`.
4. Push branch + create PR via `github.*` tools (MCP).

---

## Adapter contract (LLM function calling)

- The Orchestrator loads `openai_tool_specs()` and provides them to the model. The LLM returns a
  function name + JSON args which the Orchestrator converts to a `ToolCall` and forwards to `ToolRouter`.
- Results are structured (`ToolResult`) and can be appended back to the LLM as tool outputs.

```python
from tool_router.adapters.openai_tools import openai_tool_specs, from_openai_call
from tool_router.router import ToolRouter
from tool_router.settings import RouterConfig

specs = openai_tool_specs()
router = ToolRouter(RouterConfig(repo_root="."))

tool_call = from_openai_call("fs.read_file", '{"path":"README.md"}')
result = await router.route(tool_call)
```

---

## GitHub MCP linkage

- **Remote**: configure the MCP host to use `https://api.githubcopilot.com/mcp/` (OAuth or PAT).  
- **Local**: run the official server via Docker or a Go binary with `stdio` and pass a PAT as env.  
- Restrict capabilities with `--toolsets`/`GITHUB_TOOLSETS` (avoid `all` in prod).  
References: official GitHub MCP Server README and installation guides. citeturn2view0turn0search4

---

## Error paths and fallbacks

- If `github.*` is unavailable, proceed locally with `git.*` and surface a human‑action required note for PR creation.
- If `fs.*` denies traversal, have the Planner revise the path (keep everything under `repo_root`).

---

*Last updated: 2025‑10‑17*
