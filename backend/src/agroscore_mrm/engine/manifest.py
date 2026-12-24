"""Provenance metadata, SHA-256 hashing, and honesty-boundary constants."""

from __future__ import annotations

import hashlib
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from pydantic import BaseModel, Field

DATA_BOUNDARY: Final[str] = "synthetic_cohort_live_telemetry"
MODEL_VERSION: Final[str] = "agroscore-mrm-0.1.0"


class ProvenanceMeta(BaseModel):
    """Mandatory provenance envelope attached to every API & MCP response."""

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    source: str
    fetched_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    is_cached: bool = False
    input_sha256: str
    model_version: str = MODEL_VERSION
    data_boundary: str = DATA_BOUNDARY


def sha256_bytes(data: bytes) -> str:
    """Return hex SHA-256 digest for raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return hex SHA-256 digest for a file on disk."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_git_sha(repo_root: Path) -> str:
    """Return short git SHA if available, otherwise 'unknown'."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip() or "unknown"
    except (subprocess.SubprocessError, OSError):
        return "unknown"
