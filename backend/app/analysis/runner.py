"""Safe subprocess runner for trusted static analysis binaries only."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class BinaryRunResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None


def run_trusted_binary(
    cmd: list[str],
    *,
    cwd: Path,
    timeout_seconds: int = 30,
    max_output_bytes: int = 1_048_576,
) -> BinaryRunResult:
    """Execute a trusted analyzer binary with fixed args, timeout, and output bounds.

    Never invokes a shell and never executes repository scripts or tests.
    """
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        stdout = (completed.stdout or "")[:max_output_bytes]
        stderr = (completed.stderr or "")[:max_output_bytes]
        return BinaryRunResult(
            returncode=completed.returncode,
            stdout=stdout,
            stderr=stderr,
        )
    except subprocess.TimeoutExpired as exc:
        partial_out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        partial_err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return BinaryRunResult(
            returncode=-1,
            stdout=partial_out[:max_output_bytes],
            stderr=partial_err[:max_output_bytes],
            timed_out=True,
            error=f"Analyzer timed out after {timeout_seconds}s",
        )
    except OSError as exc:
        return BinaryRunResult(
            returncode=-1,
            stdout="",
            stderr="",
            error=f"Failed to launch analyzer: {exc}",
        )
