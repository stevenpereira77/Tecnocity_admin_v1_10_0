"""Filesystem path helpers."""
from pathlib import Path


def project_root() -> Path:
    """Return repository root from this module location."""
    return Path(__file__).resolve().parents[2]
