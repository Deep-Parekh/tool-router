# Production Deployment Guide — Entire Project

**Scope**: This guide covers deployment decisions and runbooks for the **CLI coding agent** with the
**Tool Router** component. It includes packaging strategy, topology options, GitHub MCP server setup,
configuration, security, and CI/CD. Refer to the architecture diagram: `docs/final_project_arch.png`.

---

## 1. Packaging & Repository Strategy

You have two mainstream options. Both are common in industry; choose based on org size, reuse needs,
and latency/security constraints.

### Option A — Library inside a bigger project (monorepo)
**What**: Keep `tool_router/` in the main agent repository (alongside Planner, Orchestrator, etc.).  
**Pros**
- Atomic changes: refactor router + agent in one PR.
- Lowest latency (in‑process calls), simplest deploy.
- Single version + changelog across the system.
**Cons**
- Harder to reuse across other projects.
- Tighter coupling; upgrades require app release.

**Best when**: You’re still iterating quickly, the agent is the primary consumer, and low latency matters.

### Option B — Standalone package (polyrepo), imported in‑process
**What**: Keep `tool-router` in its own repo, published to your internal PyPI (or PyPI) and versioned
semantically. The agent adds `tool-router` as a dependency.
**Pros**
- Reusable across multiple agents/IDEs/services.
- Clear API boundaries and version lifecycles.
- Easier to enforce quality gates (tests, type checks, docs) and dependabot updates.
**Cons**
- Release/version choreography for cross‑repo changes.
- Slight overhead to coordinate breaking changes.

**Best when**: Multi‑team reuse, multi‑app consumption, or compliance requires independent versioning.

### Option C — Separate **service** (JSON‑RPC/HTTP), called over the network
**What**: Run the Tool Router as a service/sidecar (exposes `tool_router.route`), agent calls over stdio/HTTP.  
**Pros**
- Language‑agnostic clients; centralizes secrets and GitHub tokens.
- Strong isolation/sandboxing, independent scaling.
- Can sit behind policy (authN/Z, audit, rate‑limits).
**Cons**
- More infra/ops (Kubernetes, TLS, HA proxies).
- Network latency vs in‑process calls.
- Extra failure modes (service health, timeouts).

**Best when**: Many clients (polyglot), stronger isolation, or platform ownership by a central team.

> **Pragmatic recommendation**: Start with **Option A** or **B** (in‑process library). Graduate to **Option C**
once you need language‑agnostic access, stronger isolation, central governance, or horizontal scale.

---

## 2. Deployment Topologies

1. **Single process** (agent + Tool Router library): simplest, fastest.  
2. **Sidecar container** (agent container + router container): isolates FS and git, simplifies secret scoping.
3. **Shared service** (router as a cluster behind an internal gateway): multi‑tenant, policy‑heavy environments.

All topologies support **GitHub MCP** via either the **remote** endpoint or a **local** server (see §4).

---

## 3. Build & Release

### Python package (uv)
```bash
uv venv && uv sync
uv run -m pytest -q
uv build  # produces wheel + sdist in ./dist
# Optionally publish to internal index or PyPI
```

### Container (router-only sidecar)
`Dockerfile` example:
```dockerfile
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install uvicorn
# Copy project and install
WORKDIR /app
COPY . /app
RUN pip install uv==0.4.20 && uv sync --frozen
ENTRYPOINT ["uv", "run", "tool-router", "serve", "--stdio"]
```
> Replace `serve --stdio` with your actual server entry once implemented.

### CI/CD (GitHub Actions excerpt)
```yaml
name: build-and-test
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v4
      - run: uv venv && uv sync
      - run: uv run -m pytest -q
  build:
    runs-on: ubuntu-latest
    needs: test
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v4
      - run: uv build
      - uses: actions/upload-artifact@v4
        with: { name: dist, path: dist/ }
```

---

## 4. GitHub MCP Server (Remote vs Local)

The **GitHub MCP Server** exposes GitHub tools (repos, issues, pull requests, actions, etc.). You can use
the **remote** managed endpoint or run a **local** server.

### 4.1 Remote (managed) MCP endpoint
- Endpoint: `https://api.githubcopilot.com/mcp/` (configured as an HTTP MCP server in hosts that support remote MCP).  
- Supports OAuth or PAT configuration through your MCP host. See the repo README (“Remote GitHub MCP Server”) for examples. citeturn2view0

> IDE hosts like VS Code, Cursor, Claude Desktop list instructions for remote MCP configuration. citeturn2view0

### 4.2 Local MCP server
**Docker** example (from the official README):
```jsonc
{
  "mcp": {
    "servers": {
      "github": {
        "command": "docker",
        "args": ["run", "-i", "--rm", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN", "ghcr.io/github/github-mcp-server"]
      }
    },
    "inputs": [{ "type": "promptString", "id": "github_token", "description": "GitHub Personal Access Token", "password": true }]
  }
}
```
- You provide a **GitHub Personal Access Token** (**PAT**) with scopes that match your needs. citeturn2view0

**Build from source (Go)**
```jsonc
{
  "mcp": {
    "servers": {
      "github": {
        "command": "/path/to/github-mcp-server",
        "args": ["stdio"],
        "env": { "GITHUB_PERSONAL_ACCESS_TOKEN": "<YOUR_TOKEN>" }
      }
    }
  }
}
```
(Official instructions: `go build` the `cmd/github-mcp-server` binary, then run with `stdio` + PAT env.) citeturn2view0

**Toolsets**
- Limit or expand features with `--toolsets` or `GITHUB_TOOLSETS` (e.g., `repos,issues,pull_requests,actions,code_security`), or `all` to enable everything. citeturn2view0

**References**
- GitHub MCP Server repo (README + install guides). citeturn2view0turn0search4
- GitHub Docs: Using the GitHub MCP server (host/IDE guidance). citeturn1view0
- Quick setup examples (`go run` and `--dynamic-toolsets`). citeturn0search9

---

## 5. Configuration & Secrets

- **Tool Router**: environment variables documented in `docs/QUICKSTART.md` and `docs/TOOL_ROUTER.md` (`TR_REPO_ROOT`, `TR_READ_ONLY`, `TR_LOG_JSON`, etc.).
- **MCP server**: provide `GITHUB_PERSONAL_ACCESS_TOKEN` with scopes aligned to the actions you will perform. Toolsets can further **scope functionality** at runtime. citeturn2view0
- Store secrets in your vault (GH Actions OIDC → cloud KMS, or sealed‑secrets). Never bake PATs into images.

---

## 6. Security Hardening

- **Sandbox**: Tool Router validates all paths under `repo_root`.
- **Read‑only mode** by default in new environments; require explicit opt‑in to enable mutations.
- **MCP toolsets**: prefer least privilege by enabling only required toolsets (avoid `all` in prod). citeturn2view0
- **Server provenance**: Prefer the **official** GitHub MCP server or managed endpoint. Third‑party MCP servers have had supply‑chain incidents; validate sources and pin digests. citeturn0news46
- **Network policy**: allowlist egress to GitHub APIs; block general outbound where possible.
- **Audit**: log all tool calls (name, args hash, result, duration). Consider tamper‑evident logs.

---

## 7. Observability & Ops

- **Logging**: enable JSON logs (`TR_LOG_JSON=1`) and ship to your aggregator (Datadog, OTEL).
- **Metrics**: count tool calls by namespace/tool, failures, timeouts; export process CPU/mem.
- **Idempotency**: pass `idempotency_key` for retried tool calls.
- **SLOs**: e.g., 99% of tool calls < 1s (fs), < 3s (git), < 5s (MCP).

---

## 8. Scaling & Reliability

- For in‑process usage: use a small async worker pool and backpressure at the Orchestrator layer.
- For the service topology: horizontal scale behind an internal load balancer; rate limit per user; circuit‑break MCP calls; retry with jitter.

---

## 9. Runbooks

- **Git errors**: capture stderr; suggest `git status` and `git reset --hard` in a scratch branch (not in prod branch).
- **MCP failures**: verify PAT validity, toolset config, and server reachability; fall back to local `git.*` when possible.
- **FS issues**: check path normalization and container mounts/permissions.

---

## 10. Recommendation Summary

- **Short term**: Keep Tool Router **in‑process** (Option A or B). Ship a small **sidecar** variant later if you need isolation.  
- **When to split into a service**: multi‑tenant platform, strict secrets isolation, or cross‑language clients.

*Last updated: 2025‑10‑17*
