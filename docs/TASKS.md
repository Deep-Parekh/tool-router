# Tool Router — Running Task List

> Estimates assume a single engineer with context. Durations are indicative.

## ✅ Completed
- [x] System integration doc (0.25d)
- [x] Production deployment guide (0.5d)
- [x] Draft design & public interfaces (0.5d)
- [x] Project scaffold + uv config + CLI entrypoint stub (0.5d)
- [x] Initial docs and tasks ledger (0.25d)
- [x] Architecture image linked in docs (0.05d)
- [x] Quickstart guide (0.1d)
- [x] Apply unified diffs (`fs.apply_patch`) with guardrails — 0.5d
- [x] Branching & checkout + safe push (`git.branch`, `git.checkout`, `git.push`) — 0.5d
- [x] JSON-RPC stdio server for `tool_router.route` — 0.5d
- [x] Routing policy + alias table + capability discovery — 0.25d
- [x] Dynamic tool availability checking — 0.25d
- [x] Comprehensive Python docstrings — 0.25d
- [x] Data flow diagram and component interaction documentation — 0.25d

## 🧭 Planned (ordered)

1. [x] Implement LocalFSClient core read ops (`fs.read_file`, `fs.list_dir`, `fs.stat`) — 0.5d
2. [x] Implement write ops with sandbox & dry-run (`fs.write_file`, `fs.ensure_dir`, `fs.delete`) — 0.75d
3. [x] Apply unified diffs (`fs.apply_patch`) with guardrails — 0.5d
4. [x] Implement GitClient core (`git.status`, `git.add`, `git.commit`) — 0.5d
5. [x] Branching & checkout + safe push (`git.branch`, `git.checkout`, `git.push`) — 0.5d
6. [x] OpenAI Tools adapter: round-trip conversion + JSON Schemas — 0.5d
7. [x] JSON-RPC stdio server for `tool_router.route` — 0.5d
8. [ ] GitHubMCPClient transport (stdio) + discovery — 1.0d
9. [x] Routing policy + alias table + capability discovery — 0.25d
10. [ ] Unit tests for `fs.*` and router selection — 0.5d
11. [ ] Integration test in a temp repo (git flow) — 1.0d
12. [ ] Logging/diagnostics polish + JSON logs toggle — 0.25d
13. [ ] Security pass (path traversal, read_only, confirms) — 0.5d
14. [ ] Docs: usage examples & troubleshooting — 0.25d

## Notes
- MCP client implementation is intentionally stubbed; we’ll integrate an official lib or a small JSON-RPC bridge later.
- We’ll treat `git` as an external dependency (must be installed on host).
