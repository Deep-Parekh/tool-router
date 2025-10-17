

---

## 15. GitHub MCP integration notes

The `GitHubMCPClient` routes `github.*` tools to the **official GitHub MCP Server**.

- **Remote server** (managed): configure your MCP host with an HTTP server pointing to
  `https://api.githubcopilot.com/mcp/` and authenticate via OAuth or PAT. citeturn2view0
- **Local server**: run the server via Docker or `go build` and connect over `stdio`. Provide a
  `GITHUB_PERSONAL_ACCESS_TOKEN` with appropriate scopes. citeturn2view0
- **Toolsets**: reduce the surface area with `--toolsets` or `GITHUB_TOOLSETS` (e.g. `repos,issues,pull_requests`);
  `all` enables every toolset. Prefer least privilege in production. citeturn2view0

> See the architecture figure (`docs/final_project_arch.png`) for where the router sits between the
> Orchestrator/Planner/LLM and external tools.

**References**
- GitHub MCP Server repository & installation guides. citeturn2view0turn0search4
- GitHub Docs: Using the GitHub MCP server (host/IDE guidance). citeturn1view0
- Quick `go run` example with dynamic toolsets. citeturn0search9
