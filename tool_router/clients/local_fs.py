from __future__ import annotations
from typing import Iterable, Any
from . import ToolClient
from pathlib import Path
import os, io, json, stat, time
import asyncio

SAFE_DEFAULT_FILE_MODE = 0o644

class LocalFSClient(ToolClient):
    """Implements fs.* operations within a sandbox rooted at repo_root."""
    namespace = "fs"

    def __init__(self, repo_root: str, *, read_only: bool = False) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.read_only = read_only

    # ---- Tool listing -----------------------------------------------------
    def list_tools(self) -> Iterable[str]:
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
        p = (self.repo_root / path).resolve()
        if not str(p).startswith(str(self.repo_root)):
            raise PermissionError(f"Path out of sandbox: {p}")
        return p

    # ---- Invocation -------------------------------------------------------
    async def invoke(self, name: str, arguments: dict[str, Any], *, dry_run: bool, timeout_s: float | None) -> dict:
        if name == "fs.list_dir":
            return self._list_dir(**arguments)
        if name == "fs.read_file":
            return self._read_file(**arguments)
        if name == "fs.stat":
            return self._stat(**arguments)
        if name == "fs.write_file":
            return await self._write_file(**arguments, dry_run=dry_run)
        if name == "fs.ensure_dir":
            return await self._ensure_dir(**arguments, dry_run=dry_run)
        if name == "fs.delete":
            return await self._delete(**arguments, dry_run=dry_run)
        if name == "fs.apply_patch":
            # Placeholder, to be implemented in a later task
            raise NotImplementedError("fs.apply_patch not implemented yet")
        raise ValueError(f"Unknown fs tool: {name}")

    async def close(self) -> None:  # no resources to release
        return None

    # ---- Implementations --------------------------------------------------
    def _list_dir(self, path: str = ".", recursive: bool = False) -> dict:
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
        if self.read_only:
            raise PermissionError("Router is in read-only mode")
        p = self._resolve(path)
        if dry_run:
            return { "dry_run": True, "would_create": str(p.resolve().relative_to(self.repo_root)) }
        p.mkdir(parents=True, exist_ok=True)
        os.chmod(p, mode)
        return { "created": str(p.resolve().relative_to(self.repo_root)) }

    async def _delete(self, path: str, recursive: bool = False, *, dry_run: bool) -> dict:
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
