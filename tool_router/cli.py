from __future__ import annotations
import json, sys
import typer
from typing import Optional
from .settings import RouterConfig
from .router import ToolRouter
from .schema import ToolCall
from .logger import get_logger

app = typer.Typer(help="Tool Router CLI")

@app.command()
def tools(repo_root: str = typer.Option(".", help="Repository root.")) -> None:
    """List tools exposed by the router."""
    cfg = RouterConfig(repo_root=repo_root)
    logger = get_logger(__name__, json=cfg.log_json, level=cfg.log_level)
    
    logger.info("cli_tools_command", repo_root=repo_root)
    
    try:
        router = ToolRouter(cfg)
        tools_list = router.list_tools()
        typer.echo(json.dumps(tools_list, indent=2))
        logger.info("cli_tools_success", tool_count=len(tools_list))
    except Exception as e:
        logger.error("cli_tools_error", error=str(e))
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)

@app.command()
def call(
    name: str = typer.Argument(..., help="Tool name, e.g., fs.read_file"),
    args: Optional[str] = typer.Option(None, "--args", help="JSON object of arguments"),
    repo_root: str = typer.Option(".", help="Repository root."),
    dry_run: bool = typer.Option(False, help="Force dry-run mode for this call."),
) -> None:
    """Invoke a tool by name with a JSON args payload."""
    cfg = RouterConfig(repo_root=repo_root)
    logger = get_logger(__name__, json=cfg.log_json, level=cfg.log_level)
    
    logger.info("cli_call_command", tool_name=name, repo_root=repo_root, dry_run=dry_run)
    
    try:
        router = ToolRouter(cfg)
        arguments = json.loads(args or "{}")
        call = ToolCall(name=name, arguments=arguments, repo_root=repo_root, dry_run=dry_run)
        import anyio
        result = anyio.run(router.route, call)
        typer.echo(json.dumps(result.model_dump(), indent=2))
        logger.info("cli_call_success", tool_name=name, success=result.ok)
    except json.JSONDecodeError as e:
        logger.error("cli_call_json_error", error=str(e), args=args)
        typer.echo(f"Invalid JSON in --args: {e}", err=True)
        raise typer.Exit(1)
    except Exception as e:
        logger.error("cli_call_error", tool_name=name, error=str(e))
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(1)

@app.command()
def serve(
    stdio: bool = typer.Option(True, help="Run a stdio JSON-RPC server."),
    repo_root: str = typer.Option(".", help="Repository root."),
    read_only: bool = typer.Option(False, help="Run in read-only mode."),
    log_json: bool = typer.Option(False, help="Output JSON logs."),
    log_level: str = typer.Option("INFO", help="Log level (DEBUG, INFO, WARN, ERROR)."),
) -> None:
    """Start a stdio JSON-RPC server exposing tool_router.route."""
    import anyio
    from .adapters.jsonrpc_server import run_stdio_server
    
    config = RouterConfig(
        repo_root=repo_root,
        read_only=read_only,
        log_json=log_json,
        log_level=log_level
    )
    
    logger = get_logger(__name__, json=config.log_json, level=config.log_level)
    logger.info("cli_serve_command", repo_root=repo_root, read_only=read_only, log_json=log_json, log_level=log_level)
    
    try:
        anyio.run(run_stdio_server, config)
    except KeyboardInterrupt:
        logger.info("cli_serve_interrupted")
        typer.echo("Server stopped.", err=True)
    except Exception as e:
        logger.error("cli_serve_error", error=str(e))
        typer.echo(f"Server error: {e}", err=True)
        raise SystemExit(1)
