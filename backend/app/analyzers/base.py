"""BaseAnalyzer — the common interface every language analyzer must implement.

Design constraints (enforced here, not scattered across callers):
- Analyzers NEVER execute submitted source code.
- All subprocess calls use shell=False with a predefined argument list.
- Temporary files are created in a controlled directory and always cleaned up.
- Output size is bounded by MAX_ANALYZER_OUTPUT_BYTES.
- A missing or misbehaving tool is reported as a structured result, not an exception.
"""
from __future__ import annotations

import abc
import logging
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.detection.language_detector import check_language_mismatch
from app.schemas.finding import Finding
from app.schemas.review import AnalyzerAvailability, SupportedLanguage

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Availability result
# ---------------------------------------------------------------------------

@dataclass
class AvailabilityResult:
    available: bool
    version: Optional[str] = None
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Analyzer result
# ---------------------------------------------------------------------------

@dataclass
class AnalyzerResult:
    findings: list[Finding] = field(default_factory=list)
    availability: AnalyzerAvailability = AnalyzerAvailability.OK
    tool_output: Optional[str] = None      # raw stdout/stderr for debugging
    error_message: Optional[str] = None


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class BaseAnalyzer(abc.ABC):
    """Abstract base for all language analyzers."""

    # Subclasses must set this to their language identifier.
    language: SupportedLanguage

    # Subclasses provide the tool executable name (resolved at runtime).
    tool_name: str

    # ---------------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------------

    def check_availability(self) -> AvailabilityResult:
        """Return whether the backing tool is installed and usable."""
        try:
            result = subprocess.run(
                self._version_command(),
                capture_output=True,
                text=True,
                timeout=10,
                shell=False,
            )
            version = result.stdout.strip() or result.stderr.strip()
            return AvailabilityResult(available=True, version=version[:200])
        except FileNotFoundError:
            return AvailabilityResult(
                available=False,
                error=f"Tool '{self.tool_name}' not found on PATH.",
            )
        except subprocess.TimeoutExpired:
            return AvailabilityResult(
                available=False,
                error=f"Tool '{self.tool_name}' version check timed out.",
            )
        except Exception as exc:  # noqa: BLE001
            return AvailabilityResult(available=False, error=str(exc))

    def analyze(self, source_code: str) -> AnalyzerResult:
        """Run static analysis on *source_code* and return structured findings.

        This method:
        1. Validates input.
        2. Checks tool availability.
        3. Writes source to a controlled temp file.
        4. Runs the tool via subprocess (shell=False, timeout enforced).
        5. Parses tool output into Finding objects.
        6. Cleans up the temp file unconditionally.
        7. Returns an AnalyzerResult — never raises to the caller.
        """
        # --- 1. Input validation
        validation_error = self._validate_source(source_code)
        if validation_error:
            return AnalyzerResult(
                availability=AnalyzerAvailability.ERROR,
                error_message=validation_error,
            )

        # --- 2. Tool availability
        availability = self.check_availability()
        if not availability.available:
            return AnalyzerResult(
                availability=AnalyzerAvailability.UNAVAILABLE,
                error_message=availability.error,
            )

        # --- 3–6. Write, run, parse, clean up
        with tempfile.TemporaryDirectory(prefix="codesentinel_") as tmpdir:
            source_path = self._write_source(source_code, Path(tmpdir))
            return self._run_and_parse(source_code, source_path)

    # ---------------------------------------------------------------------------
    # Abstract methods — subclasses implement these
    # ---------------------------------------------------------------------------

    @abc.abstractmethod
    def _version_command(self) -> list[str]:
        """Return the command list used to check tool version/availability."""

    @abc.abstractmethod
    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        """Write *source_code* to a file in *tmp_dir* and return its path."""

    @abc.abstractmethod
    def _build_command(self, source_path: Path) -> list[str]:
        """Return the full argument list to invoke the analyzer."""

    @abc.abstractmethod
    def _parse_output(
        self,
        stdout: str,
        stderr: str,
        return_code: int,
        source_code: str,
    ) -> list[Finding]:
        """Parse raw tool output into a list of Finding objects."""

    # ---------------------------------------------------------------------------
    # Protected helpers — available to all subclasses
    # ---------------------------------------------------------------------------

    def _validate_source(self, source_code: str) -> Optional[str]:
        """Return an error string if source_code is invalid, else None."""
        if not source_code or not source_code.strip():
            return "Source code is empty."
        if len(source_code.encode("utf-8")) > settings.max_source_bytes:
            return (
                f"Source code exceeds maximum size "
                f"({settings.max_source_bytes} bytes)."
            )
        mismatch = check_language_mismatch(source_code, self.language)
        if mismatch is not None:
            return (
                f"Input does not appear to be {self.language.value} code "
                f"(detected {mismatch.value})."
            )
        return None

    def _run_and_parse(self, source_code: str, source_path: Path) -> AnalyzerResult:
        """Execute the tool and parse its output. Handles timeouts and errors."""
        cmd = self._build_command(source_path)
        logger.debug("Running analyzer: %s", " ".join(cmd))

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.analyzer_timeout_seconds,
                shell=False,                 # never shell=True
                cwd=str(source_path.parent),
            )
        except subprocess.TimeoutExpired:
            logger.warning("Analyzer %s timed out after %ss", self.tool_name, settings.analyzer_timeout_seconds)
            return AnalyzerResult(
                availability=AnalyzerAvailability.TIMEOUT,
                error_message=f"Analyzer timed out after {settings.analyzer_timeout_seconds}s.",
            )
        except FileNotFoundError:
            return AnalyzerResult(
                availability=AnalyzerAvailability.UNAVAILABLE,
                error_message=f"Tool '{self.tool_name}' not found.",
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected analyzer error: %s", exc)
            return AnalyzerResult(
                availability=AnalyzerAvailability.ERROR,
                error_message=str(exc),
            )

        # Bound output size
        stdout = proc.stdout[: settings.max_analyzer_output_bytes]
        stderr = proc.stderr[: settings.max_analyzer_output_bytes]

        try:
            findings = self._parse_output(stdout, stderr, proc.returncode, source_code)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to parse analyzer output: %s", exc)
            return AnalyzerResult(
                availability=AnalyzerAvailability.ERROR,
                tool_output=stdout or stderr,
                error_message=f"Failed to parse tool output: {exc}",
            )

        return AnalyzerResult(
            findings=findings,
            availability=AnalyzerAvailability.OK,
            tool_output=(stdout or stderr)[:2000],
        )

    def _clamp_line(self, line: Optional[int], source_code: str) -> Optional[int]:
        """Validate a line number against the actual source; return None if out of range."""
        if line is None:
            return None
        total_lines = source_code.count("\n") + 1
        if line < 1 or line > total_lines:
            logger.debug(
                "Dropping out-of-range line reference %d (source has %d lines)",
                line, total_lines,
            )
            return None
        return line
