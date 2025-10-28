from __future__ import annotations
from typing import Iterable, Any
from . import ToolClient
from pathlib import Path
import os, io, json, stat, time
import asyncio
import traceback
from ..logger import get_logger

SAFE_DEFAULT_FILE_MODE = 0o644

class LocalFSClient(ToolClient):
    """Implements fs.* operations within a sandbox rooted at repo_root."""
    namespace = "fs"

    def __init__(self, repo_root: str, *, read_only: bool = False) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.read_only = read_only
        self.logger = get_logger(__name__)
        
        self.logger.info(
            "fs_client_initialized",
            repo_root=str(self.repo_root),
            read_only=read_only
        )

    # ---- Tool listing -----------------------------------------------------
    def list_tools(self) -> Iterable[str]:
        """List all available filesystem tools.
        
        Returns:
            List of filesystem tool names
        """
        return [
            "fs.list_dir",
            "fs.read_file",
            "fs.write_file",
            "fs.ensure_dir",
            "fs.delete",
            "fs.stat",
            "fs.apply_patch",
        ]

    # ---- Helpers ----------------------------------------------------------
    def _resolve(self, path: str) -> Path:
        """Resolve a path relative to repo_root and validate it's within sandbox.
        
        Args:
            path: Path to resolve (relative to repo_root)
            
        Returns:
            Resolved Path object
            
        Raises:
            PermissionError: If path is outside the sandbox
        """
        p = (self.repo_root / path).resolve()
        if not str(p).startswith(str(self.repo_root)):
            self.logger.warning(
                "path_traversal_attempt",
                requested_path=path,
                resolved_path=str(p),
                repo_root=str(self.repo_root)
            )
            raise PermissionError(f"Path out of sandbox: {p}")
        return p

    # ---- Invocation -------------------------------------------------------
    async def invoke(self, name: str, arguments: dict[str, Any], *, dry_run: bool, timeout_s: float | None) -> dict:
        """Invoke a filesystem tool by name.
        
        Args:
            name: The filesystem tool name
            arguments: Tool arguments
            dry_run: If True, don't perform mutations
            timeout_s: Timeout in seconds (unused for filesystem operations)
            
        Returns:
            Tool result dictionary
            
        Raises:
            ValueError: If tool name is unknown
        """
        self.logger.info(
            "fs_tool_invoke",
            tool_name=name,
            dry_run=dry_run,
            read_only=self.read_only
        )
        
        try:
            if name == "fs.list_dir":
                result = self._list_dir(**arguments)
            elif name == "fs.read_file":
                result = self._read_file(**arguments)
            elif name == "fs.stat":
                result = self._stat(**arguments)
            elif name == "fs.write_file":
                result = await self._write_file(**arguments, dry_run=dry_run)
            elif name == "fs.ensure_dir":
                result = await self._ensure_dir(**arguments, dry_run=dry_run)
            elif name == "fs.delete":
                result = await self._delete(**arguments, dry_run=dry_run)
            elif name == "fs.apply_patch":
                result = await self._apply_patch(**arguments, dry_run=dry_run)
            else:
                self.logger.error("unknown_fs_tool", tool_name=name)
                raise ValueError(f"Unknown fs tool: {name}")
            
            self.logger.info("fs_tool_success", tool_name=name)
            return result
            
        except Exception as e:
            self.logger.error(
                "fs_tool_error",
                tool_name=name,
                error=str(e),
                traceback=traceback.format_exc()
            )
            raise

    async def close(self) -> None:
        """Close the filesystem client (no resources to cleanup)."""
        return None

    # ---- Implementations --------------------------------------------------
    def _list_dir(self, path: str = ".", recursive: bool = False) -> dict:
        """List directory contents.
        
        Args:
            path: Directory path to list
            recursive: If True, list recursively
            
        Returns:
            Dict containing list of items with type and path
            
        Raises:
            FileNotFoundError: If directory doesn't exist
        """
        base = self._resolve(path)
        if not base.exists():
            raise FileNotFoundError(str(base))
        if recursive:
            items = []
            for root, dirs, files in os.walk(base):
                rel_root = str(Path(root).resolve().relative_to(self.repo_root))
                for d in dirs:
                    items.append({ "type": "dir", "path": str(Path(rel_root) / d) })
                for f in files:
                    items.append({ "type": "file", "path": str(Path(rel_root) / f) })
        else:
            items = []
            for entry in base.iterdir():
                items.append({
                    "type": "dir" if entry.is_dir() else "file",
                    "path": str(entry.resolve().relative_to(self.repo_root))
                })
        return { "items": items }

    def _read_file(self, path: str, encoding: str = "utf-8", max_bytes: int | None = None) -> dict:
        """Read file contents.
        
        Args:
            path: File path to read
            encoding: Text encoding to use
            max_bytes: Maximum bytes to read (if None, read entire file)
            
        Returns:
            Dict containing file text or raw bytes
            
        Raises:
            FileNotFoundError: If file doesn't exist
        """
        p = self._resolve(path)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError(str(p))
        data = p.read_bytes()
        if max_bytes is not None:
            data = data[:max_bytes]
        try:
            text = data.decode(encoding)
            return { "text": text, "encoding": encoding }
        except UnicodeDecodeError:
            # Return base64 if not decodable—defer for future task.
            return { "bytes": list(data) }

    def _stat(self, path: str) -> dict:
        """Get file/directory statistics.
        
        Args:
            path: File or directory path
            
        Returns:
            Dict containing file stats (size, mtime, mode, etc.)
        """
        p = self._resolve(path)
        st = p.stat()
        return {
            "path": str(p.resolve().relative_to(self.repo_root)),
            "size": st.st_size,
            "mtime": st.st_mtime,
            "is_dir": p.is_dir(),
            "is_file": p.is_file(),
            "mode": stat.S_IMODE(st.st_mode),
        }

    async def _write_file(self, path: str, content: str, encoding: str = "utf-8", create_dirs: bool = True, mode: int = SAFE_DEFAULT_FILE_MODE, *, dry_run: bool) -> dict:
        """Write content to a file.
        
        Args:
            path: File path to write
            content: Content to write
            encoding: Text encoding to use
            create_dirs: If True, create parent directories
            mode: File permissions (octal)
            dry_run: If True, don't actually write
            
        Returns:
            Dict indicating success or dry-run status
            
        Raises:
            PermissionError: If router is in read-only mode
        """
        if self.read_only:
            raise PermissionError("Router is in read-only mode")
        p = self._resolve(path)
        if create_dirs:
            p.parent.mkdir(parents=True, exist_ok=True)
        if dry_run:
            return { "dry_run": True, "would_write": str(p.resolve().relative_to(self.repo_root)) }
        p.write_text(content, encoding=encoding)
        os.chmod(p, mode)
        return { "written": str(p.resolve().relative_to(self.repo_root)) }

    async def _ensure_dir(self, path: str, mode: int = 0o755, *, dry_run: bool) -> dict:
        """Create directory if it doesn't exist.
        
        Args:
            path: Directory path to create
            mode: Directory permissions (octal)
            dry_run: If True, don't actually create
            
        Returns:
            Dict indicating success or dry-run status
            
        Raises:
            PermissionError: If router is in read-only mode
        """
        if self.read_only:
            raise PermissionError("Router is in read-only mode")
        p = self._resolve(path)
        if dry_run:
            return { "dry_run": True, "would_create": str(p.resolve().relative_to(self.repo_root)) }
        p.mkdir(parents=True, exist_ok=True)
        os.chmod(p, mode)
        return { "created": str(p.resolve().relative_to(self.repo_root)) }

    async def _delete(self, path: str, recursive: bool = False, *, dry_run: bool) -> dict:
        """Delete file or directory.
        
        Args:
            path: File or directory path to delete
            recursive: If True, delete directories recursively
            dry_run: If True, don't actually delete
            
        Returns:
            Dict indicating success or dry-run status
            
        Raises:
            PermissionError: If router is in read-only mode
        """
        if self.read_only:
            raise PermissionError("Router is in read-only mode")
        p = self._resolve(path)
        if dry_run:
            return { "dry_run": True, "would_delete": str(p.resolve().relative_to(self.repo_root)) }
        if p.is_dir():
            if recursive:
                import shutil
                shutil.rmtree(p)
            else:
                p.rmdir()
        else:
            p.unlink(missing_ok=True)
        return { "deleted": str(p.resolve().relative_to(self.repo_root)) }

    async def _apply_patch(self, patch: str, target_file: str | None = None, *, dry_run: bool) -> dict:
        """Apply a unified diff patch to files within the sandbox.
        
        Args:
            patch: The unified diff patch content (string)
            target_file: Optional specific file to apply patch to (if None, auto-detect from patch)
            dry_run: If True, validate patch but don't apply changes
            
        Returns:
            dict: Result containing applied changes or dry-run preview
            
        Raises:
            PermissionError: If router is in read-only mode
            ValueError: If patch is invalid or files are outside sandbox
            FileNotFoundError: If target files don't exist
        """
        if self.read_only and not dry_run:
            raise PermissionError("Router is in read-only mode")
        
        # Parse the patch to extract file paths and validate they're in sandbox
        patch_info = self._parse_patch(patch)
        
        if dry_run:
            return {
                "dry_run": True,
                "would_apply": patch_info["files"],
                "operations": patch_info["operations"]
            }
        
        # Apply the patch
        applied_files = []
        for file_path in patch_info["files"]:
            target_path = self._resolve(file_path)
            if not target_path.exists():
                raise FileNotFoundError(f"Target file does not exist: {file_path}")
            
            # Read current content
            current_content = target_path.read_text(encoding='utf-8')
            
            # Apply patch to this file
            new_content = self._apply_patch_to_content(current_content, patch, file_path)
            
            # Write back
            target_path.write_text(new_content, encoding='utf-8')
            applied_files.append(file_path)
        
        return {
            "applied": applied_files,
            "operations": patch_info["operations"]
        }

    def _parse_patch(self, patch: str) -> dict:
        """Parse a unified diff patch and validate file paths are in sandbox.
        
        Args:
            patch: The unified diff patch content
            
        Returns:
            dict: Parsed patch information with file paths and operations
            
        Raises:
            ValueError: If patch is invalid or contains paths outside sandbox
        """
        lines = patch.split('\n')
        files = set()
        operations = []
        
        i = 0
        while i < len(lines):
            line = lines[i]
            
            # Look for file headers (--- and +++ lines)
            if line.startswith('--- '):
                if i + 1 < len(lines) and lines[i + 1].startswith('+++ '):
                    # Extract file path from +++ line (new file)
                    file_line = lines[i + 1]
                    if file_line.startswith('+++ '):
                        file_path = file_line[4:].split('\t')[0]  # Remove +++ and ignore timestamps
                        # Remove git diff prefixes (a/ and b/)
                        if file_path.startswith('b/'):
                            file_path = file_path[2:]
                        elif file_path.startswith('a/'):
                            file_path = file_path[2:]
                        
                        if file_path != '/dev/null':  # Skip deletions
                            # Validate path is in sandbox
                            try:
                                resolved = self._resolve(file_path)
                                files.add(file_path)
                            except PermissionError:
                                raise ValueError(f"Patch file path outside sandbox: {file_path}")
                    i += 2
                    continue
            
            # Count additions and deletions
            if line.startswith('+') and not line.startswith('+++'):
                operations.append('add')
            elif line.startswith('-') and not line.startswith('---'):
                operations.append('delete')
            
            i += 1
        
        if not files:
            raise ValueError("No valid files found in patch")
        
        return {
            "files": list(files),
            "operations": operations
        }

    def _apply_patch_to_content(self, current_content: str, patch: str, file_path: str) -> str:
        """Apply a unified diff patch to file content.
        
        This is a simplified implementation that handles basic unified diff format.
        For production use, consider using a library like `unidiff` or `patch`.
        
        Args:
            current_content: Current file content
            patch: The patch content
            file_path: Path of the file being patched (for context)
            
        Returns:
            str: New file content after applying patch
            
        Raises:
            ValueError: If patch cannot be applied cleanly
        """
        lines = patch.split('\n')
        current_lines = current_content.split('\n')
        new_lines = []
        
        i = 0
        patch_line_idx = 0
        
        while patch_line_idx < len(lines):
            line = lines[patch_line_idx]
            
            # Skip file headers
            if line.startswith('--- ') or line.startswith('+++ '):
                patch_line_idx += 1
                continue
            
            # Skip hunk headers (lines starting with @@)
            if line.startswith('@@'):
                patch_line_idx += 1
                continue
            
            # Process patch lines
            if line.startswith(' '):
                # Context line - should match current content
                if i < len(current_lines) and current_lines[i] == line[1:]:
                    new_lines.append(current_lines[i])
                    i += 1
                else:
                    raise ValueError(f"Patch context mismatch at line {i+1} in {file_path}")
            elif line.startswith('-'):
                # Deletion line - skip this line from current content
                if i < len(current_lines) and current_lines[i] == line[1:]:
                    i += 1
                else:
                    raise ValueError(f"Patch deletion mismatch at line {i+1} in {file_path}")
            elif line.startswith('+'):
                # Addition line - add this line to new content
                new_lines.append(line[1:])
            elif line == '':
                # Empty line in patch
                pass
            else:
                raise ValueError(f"Invalid patch line format: {line}")
            
            patch_line_idx += 1
        
        # Add any remaining lines from current content
        while i < len(current_lines):
            new_lines.append(current_lines[i])
            i += 1
        
        return '\n'.join(new_lines)
