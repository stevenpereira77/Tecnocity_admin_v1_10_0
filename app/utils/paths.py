"""Filesystem path helpers for source and frozen (.exe) execution."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


def is_frozen() -> bool:
    """Return True when running from a frozen executable (PyInstaller/Nuitka)."""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """Return the read-only bundle root containing bundled assets (e.g. assets/app.qss)."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _is_writable_dir(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=directory, prefix=".write_probe_", delete=True):
            return True
    except OSError:
        return False


def app_data_root() -> Path:
    """Return the writable base folder for database, logs and user configuration.

    In source mode this matches ``project_root()``. In frozen ``.exe`` mode it
    prefers the executable folder (portable mode) when writable, and falls back
    to ``%LOCALAPPDATA%/TecnocityAdmin`` when installed in a protected folder
    such as ``Program Files``.
    """
    if not is_frozen():
        return project_root()
    exe_dir = Path(sys.executable).resolve().parent
    if _is_writable_dir(exe_dir):
        return exe_dir
    local_app_data = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return local_app_data / "TecnocityAdmin"
