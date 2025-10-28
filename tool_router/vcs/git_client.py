from __future__ import annotations
from typing import Iterable, Any
from ..clients import ToolClient
from pathlib import Path
import subprocess, shlex, os
import traceback
from ..logger import get_logger

class GitClient(ToolClient):
    """Implements git.* operations via the system `git` executable.

    NOTE: Commands are executed within `repo_root` using subprocess.
    Mutating operations are disabled when `read_only=True` or `dry_run=True`.
    """
    namespace = "git"

    def __init__(self, repo_root: str, *, read_only: bool = False) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.read_only = read_only
        self.logger = get_logger(__name__)
        
        self.logger.info(
            "git_client_initialized",
            repo_root=str(self.repo_root),
            read_only=read_only
        )

    def list_tools(self) -> Iterable[str]:
        """List all available git tools.
        
        Returns:
            List of git tool names
        """
        return ["git.status", "git.add", "git.commit", "git.branch", "git.checkout", "git.push"]

    def _run(self, cmd: str) -> tuple[int, str, str]:
        """Execute a git command and return the result.
        
        Args:
            cmd: Git command string to execute
            
        Returns:
            Tuple of (return_code, stdout, stderr)
        """
        self.logger.debug("git_command_executing", command=cmd, repo_root=str(self.repo_root))
        
        try:
            proc = subprocess.run(shlex.split(cmd), cwd=self.repo_root, capture_output=True, text=True)
            
            self.logger.debug(
                "git_command_completed",
                command=cmd,
                return_code=proc.returncode,
                stdout_length=len(proc.stdout),
                stderr_length=len(proc.stderr)
            )
            
            if proc.returncode != 0:
                self.logger.warning(
                    "git_command_failed",
                    command=cmd,
                    return_code=proc.returncode,
                    stderr=proc.stderr
                )
            
            return proc.returncode, proc.stdout, proc.stderr
            
        except Exception as e:
            self.logger.error(
                "git_command_error",
                command=cmd,
                error=str(e),
                traceback=traceback.format_exc()
            )
            raise

    async def invoke(self, name: str, arguments: dict[str, Any], *, dry_run: bool, timeout_s: float | None) -> dict:
        """Invoke a git tool by name.
        
        Args:
            name: The git tool name
            arguments: Tool arguments
            dry_run: If True, don't perform mutations
            timeout_s: Timeout in seconds (unused for git commands)
            
        Returns:
            Tool result dictionary
            
        Raises:
            ValueError: If tool name is unknown
        """
        self.logger.info(
            "git_tool_invoke",
            tool_name=name,
            dry_run=dry_run,
            read_only=self.read_only
        )
        
        try:
            if name == "git.status":
                result = self._status()
            elif name == "git.add":
                result = await self._add(**arguments, dry_run=dry_run)
            elif name == "git.commit":
                result = await self._commit(**arguments, dry_run=dry_run)
            elif name == "git.branch":
                result = await self._branch(**arguments, dry_run=dry_run)
            elif name == "git.checkout":
                result = await self._checkout(**arguments, dry_run=dry_run)
            elif name == "git.push":
                result = await self._push(**arguments, dry_run=dry_run)
            else:
                self.logger.error("unknown_git_tool", tool_name=name)
                raise ValueError(f"Unknown git tool: {name}")
            
            self.logger.info("git_tool_success", tool_name=name)
            return result
            
        except Exception as e:
            self.logger.error(
                "git_tool_error",
                tool_name=name,
                error=str(e),
                traceback=traceback.format_exc()
            )
            raise

    async def close(self) -> None:
        """Close the git client (no resources to cleanup)."""
        return None

    # ---- Implementations --------------------------------------------------
    def _status(self) -> dict:
        """Get git repository status.
        
        Returns:
            Dict containing git status output
            
        Raises:
            RuntimeError: If git command fails
        """
        code, out, err = self._run("git status --porcelain=v1 -b")
        if code != 0:
            raise RuntimeError(err.strip())
        return {"status": out}

    async def _add(self, paths: list[str] | None = None, add_all: bool = False, *, dry_run: bool) -> dict:
        """Stage files for commit.
        
        Args:
            paths: List of file paths to stage
            add_all: If True, stage all changes
            dry_run: If True, don't actually stage files
            
        Returns:
            Dict indicating success or dry-run status
            
        Raises:
            ValueError: If paths not provided when add_all=False
            RuntimeError: If git command fails
        """
        if dry_run or self.read_only:
            return {"dry_run": True}
        if add_all:
            cmd = "git add -A"
        else:
            if not paths:
                raise ValueError("paths must be provided when add_all is False")
            joined = " ".join(shlex.quote(p) for p in paths)
            cmd = f"git add {joined}"
        code, out, err = self._run(cmd)
        if code != 0:
            raise RuntimeError(err.strip())
        return {"ok": True}

    async def _commit(self, message: str, signoff: bool = False, allow_empty: bool = False, *, dry_run: bool) -> dict:
        """Commit staged changes.
        
        Args:
            message: Commit message
            signoff: Add Signed-off-by line
            allow_empty: Allow empty commits
            dry_run: If True, don't actually commit
            
        Returns:
            Dict containing commit info or dry-run status
            
        Raises:
            ValueError: If message is empty
            RuntimeError: If git command fails
        """
        if dry_run or self.read_only:
            return {"dry_run": True, "message": message}
        message = message.replace("\n", "\n").strip()
        if not message:
            raise ValueError("commit message must not be empty")
        flags = []
        if signoff:
            flags.append("--signoff")
        if allow_empty:
            flags.append("--allow-empty")
        cmd = f"git commit {' '.join(flags)} -m {shlex.quote(message)}"
        code, out, err = self._run(cmd)
        if code != 0:
            raise RuntimeError(err.strip())
        return {"commit": out.strip()}

    async def _branch(self, name: str | None = None, list_only: bool = False, *, dry_run: bool) -> dict:
        """Create a new branch or list existing branches.
        
        Args:
            name: Branch name to create
            list_only: If True, only list branches
            dry_run: If True, don't actually create branch
            
        Returns:
            Dict containing branch info or list of branches
            
        Raises:
            ValueError: If name not provided when list_only=False
            RuntimeError: If git command fails
        """
        if list_only:
            code, out, err = self._run("git branch --list --format='%(refname:short)'")
            if code != 0:
                raise RuntimeError(err.strip())
            branches = [b.strip().strip("'") for b in out.splitlines() if b.strip()]
            return {"branches": branches}
        if dry_run or self.read_only:
            return {"dry_run": True, "would_create_branch": name}
        if not name:
            raise ValueError("branch name required unless list_only=True")
        code, out, err = self._run(f"git branch {shlex.quote(name)}")
        if code != 0:
            raise RuntimeError(err.strip())
        return {"created": name}

    async def _checkout(self, name: str, create: bool = False, *, dry_run: bool) -> dict:
        """Checkout a branch.
        
        Args:
            name: Branch name to checkout
            create: If True, create branch if it doesn't exist
            dry_run: If True, don't actually checkout
            
        Returns:
            Dict indicating checkout success or dry-run status
            
        Raises:
            RuntimeError: If git command fails
        """
        if dry_run or self.read_only:
            return {"dry_run": True, "would_checkout": name, "create": create}
        cmd = "git checkout -b" if create else "git checkout"
        code, out, err = self._run(f"{cmd} {shlex.quote(name)}")
        if code != 0:
            raise RuntimeError(err.strip())
        return {"checked_out": name}

    async def _push(self, remote: str = "origin", branch: str | None = None, set_upstream: bool = True, *, dry_run: bool) -> dict:
        """Push commits to remote repository.
        
        Args:
            remote: Remote repository name
            branch: Branch to push (if None, push current branch)
            set_upstream: If True, set upstream tracking
            dry_run: If True, don't actually push
            
        Returns:
            Dict indicating push success or dry-run status
            
        Raises:
            RuntimeError: If git command fails
        """
        if dry_run or self.read_only:
            return {"dry_run": True, "would_push": {"remote": remote, "branch": branch}}
        flags = " -u" if set_upstream else ""
        if branch:
            cmd = f"git push{flags} {shlex.quote(remote)} {shlex.quote(branch)}"
        else:
            cmd = f"git push{flags}"
        code, out, err = self._run(cmd)
        if code != 0:
            raise RuntimeError(err.strip())
        return {"pushed": True, "remote": remote, "branch": branch}
