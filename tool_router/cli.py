from __future__ import annotations
import json, sys
import typer
from typing import Optional
from .settings import RouterConfig
from .router import ToolRouter
from .schema import ToolCall

app = typer.Typer(help="Tool Router CLI")

@app.command()
def tools(repo_root: str = typer.Option(".", help="Repository root.")) -> None:
    """List tools exposed by the router."""
    cfg = RouterConfig(repo_root=repo_root)
    router = ToolRouter(cfg)
    typer.echo(json.dumps(router.list_tools(), indent=2))

@app.command()
def call(
    name: str = typer.Argument(..., help="Tool name, e.g., fs.read_file"),
    args: Optional[str] = typer.Option(None, "--args", help="JSON object of arguments"),
    repo_root: str = typer.Option(".", help="Repository root."),
    dry_run: bool = typer.Option(False, help="Force dry-run mode for this call."),
) -> None:
    """Invoke a tool by name with a JSON args payload."""
    cfg = RouterConfig(repo_root=repo_root)
    router = ToolRouter(cfg)
    arguments = json.loads(args or "{}")
    call = ToolCall(name=name, arguments=arguments, repo_root=repo_root, dry_run=dry_run)
    import anyio
    result = anyio.run(router.route, call)
    typer.echo(json.dumps(result.model_dump(), indent=2))

@app.command()
def serve(
    stdio: bool = typer.Option(True, help="Run a stdio JSON-RPC server."),
    repo_root: str = typer.Option(".", help="Repository root."),
    read_only: bool = typer.Option(False, help="Run in read-only mode."),
    log_json: bool = typer.Option(False, help="Output JSON logs."),
) -> None:
    """Start a stdio JSON-RPC server exposing tool_router.route."""
    import anyio
    from .adapters.jsonrpc_server import run_stdio_server
    
    config = RouterConfig(
        repo_root=repo_root,
        read_only=read_only,
        log_json=log_json
    )
    
    try:
        anyio.run(run_stdio_server, config)
    except KeyboardInterrupt:
        typer.echo("Server stopped.", err=True)
    except Exception as e:
        typer.echo(f"Server error: {e}", err=True)
        raise SystemExit(1)
