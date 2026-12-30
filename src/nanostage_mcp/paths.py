"""Cross-platform environment discovery for nanostage-mcp."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path


def _candidate_blender_paths() -> list[Path]:
    return [
        Path(r"C:\Tools\blender-4.5.15-windows-x64\blender.exe"),
        Path(r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"),
        Path(r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe"),
        Path(r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"),
        Path("/Applications/Blender.app/Contents/MacOS/Blender"),
        Path("/usr/bin/blender"),
    ]


def blender_exe() -> str | None:
    env = os.environ.get("BLENDER_EXE")
    if env and Path(env).exists():
        return env
    for cand in _candidate_blender_paths():
        if cand.exists():
            return str(cand)
    for name in ("blender", "blender.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


def workdir() -> Path:
    env = os.environ.get("NANOSTAGE_MCP_WORKDIR")
    p = Path(env).expanduser() if env else Path.home() / "nanostage-mcp-out"
    p.mkdir(parents=True, exist_ok=True)
    return p


def tmpdir() -> Path:
    return Path(tempfile.gettempdir())
