"""Safe repository file inventory, language/tier detection, and exclusion policy.

Never executes repository files, build scripts, or tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.schemas.review import CoverageTier, FileRecord

_EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    "target",
    "vendor",
    ".next",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "coverage",
    ".idea",
    ".vscode",
}

_BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".class", ".jar", ".war",
    ".pyc", ".pyo", ".pyd", ".wasm",
    ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".mov", ".sqlite", ".db",
}

_LOCK_OR_GENERATED_FILES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "cargo.lock",
}

_EXTENSION_LANGUAGES: dict[str, tuple[str, CoverageTier]] = {
    ".py": ("python", CoverageTier.DEEP),
    ".pyw": ("python", CoverageTier.DEEP),
    ".js": ("javascript", CoverageTier.DEEP),
    ".mjs": ("javascript", CoverageTier.DEEP),
    ".cjs": ("javascript", CoverageTier.DEEP),
    ".jsx": ("javascript", CoverageTier.DEEP),
    ".ts": ("typescript", CoverageTier.DEEP),
    ".tsx": ("typescript", CoverageTier.DEEP),
    ".java": ("java", CoverageTier.DEEP),
    ".cpp": ("cpp", CoverageTier.DEEP),
    ".cc": ("cpp", CoverageTier.DEEP),
    ".cxx": ("cpp", CoverageTier.DEEP),
    ".hpp": ("cpp", CoverageTier.DEEP),
    ".h": ("cpp", CoverageTier.DEEP),
    ".c": ("c", CoverageTier.DEEP),
    ".go": ("go", CoverageTier.PARTIAL),
    ".rs": ("rust", CoverageTier.PARTIAL),
    ".cs": ("csharp", CoverageTier.PARTIAL),
    ".rb": ("ruby", CoverageTier.PARTIAL),
    ".php": ("php", CoverageTier.PARTIAL),
    ".kt": ("kotlin", CoverageTier.PARTIAL),
    ".swift": ("swift", CoverageTier.PARTIAL),
    ".json": ("json", CoverageTier.INVENTORY_ONLY),
    ".yaml": ("yaml", CoverageTier.INVENTORY_ONLY),
    ".yml": ("yaml", CoverageTier.INVENTORY_ONLY),
    ".toml": ("toml", CoverageTier.INVENTORY_ONLY),
    ".md": ("markdown", CoverageTier.INVENTORY_ONLY),
    ".html": ("html", CoverageTier.INVENTORY_ONLY),
    ".css": ("css", CoverageTier.INVENTORY_ONLY),
    ".sql": ("sql", CoverageTier.INVENTORY_ONLY),
    ".sh": ("shell", CoverageTier.INVENTORY_ONLY),
}

_MANIFEST_NAMES = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "cmakelists.txt",
    "cargo.toml",
    "go.mod",
}

_CONFIG_NAMES = {
    "tsconfig.json",
    "vite.config.ts",
    "vite.config.js",
    "ruff.toml",
    "pytest.ini",
    "dockerfile",
    ".env.example",
}


@dataclass
class SkippedFile:
    relative_path: str
    reason: str


@dataclass
class InventoryResult:
    files: list[FileRecord] = field(default_factory=list)
    skipped: list[SkippedFile] = field(default_factory=list)
    languages: dict[str, int] = field(default_factory=dict)
    manifests: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)
    total_source_bytes: int = 0


def _is_test_path(rel_path: str) -> bool:
    lower = rel_path.lower()
    name = lower.rsplit("/", 1)[-1]
    return (
        "/tests/" in f"/{lower}"
        or "/test/" in f"/{lower}"
        or name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or name.endswith("test.java")
    )


def _detect_language(path: Path) -> tuple[Optional[str], CoverageTier]:
    ext = path.suffix.lower()
    if ext in _EXTENSION_LANGUAGES:
        return _EXTENSION_LANGUAGES[ext]
    if path.name.lower() == "dockerfile":
        return ("dockerfile", CoverageTier.INVENTORY_ONLY)
    return (None, CoverageTier.INVENTORY_ONLY)


def inventory_repository(
    workspace_root: Path,
    *,
    max_file_bytes: int | None = None,
    max_file_count: int | None = None,
    max_total_source_bytes: int | None = None,
) -> InventoryResult:
    """Walk *workspace_root* safely and classify eligible files and exclusions."""
    root = workspace_root.resolve()
    file_limit = max_file_bytes if max_file_bytes is not None else settings.max_file_bytes
    count_limit = max_file_count if max_file_count is not None else settings.max_file_count
    total_limit = (
        max_total_source_bytes
        if max_total_source_bytes is not None
        else settings.max_total_source_bytes
    )

    result = InventoryResult()

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current_dir = Path(dirpath)

        # Prune excluded or symlinked directories in-place
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            candidate = current_dir / d
            rel_dir = candidate.relative_to(root).as_posix()
            if candidate.is_symlink():
                result.skipped.append(SkippedFile(relative_path=rel_dir, reason="symlink"))
                continue
            if d.lower() in _EXCLUDED_DIRS:
                result.skipped.append(SkippedFile(relative_path=rel_dir, reason="excluded_directory"))
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = current_dir / fname
            rel_path = fpath.relative_to(root).as_posix()

            if fpath.is_symlink():
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="symlink"))
                continue

            resolved = fpath.resolve()
            if not resolved.is_relative_to(root):
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="path_traversal"))
                continue

            lower_name = fname.lower()
            ext = fpath.suffix.lower()

            if lower_name in _LOCK_OR_GENERATED_FILES or lower_name.endswith((".min.js", ".min.css")):
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="generated_or_lockfile"))
                continue

            if ext in _BINARY_EXTENSIONS:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="binary_file"))
                continue

            size_bytes = fpath.stat().st_size
            if size_bytes > file_limit:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="oversized_file"))
                continue

            if len(result.files) >= count_limit:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="max_file_count_reached"))
                continue

            if result.total_source_bytes + size_bytes > total_limit:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="max_total_source_bytes_reached"))
                continue

            raw_bytes = fpath.read_bytes()
            if b"\x00" in raw_bytes[:8192]:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="binary_file"))
                continue

            try:
                text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                result.skipped.append(SkippedFile(relative_path=rel_path, reason="decode_error"))
                continue

            language, tier = _detect_language(fpath)
            line_count = text.count("\n") + 1 if text else 0
            sha256 = hashlib.sha256(raw_bytes).hexdigest()

            result.files.append(
                FileRecord(
                    relative_path=rel_path,
                    language=language,
                    coverage_tier=tier,
                    size_bytes=size_bytes,
                    line_count=line_count,
                    sha256=sha256,
                )
            )
            result.total_source_bytes += size_bytes

            lang_key = language or "other"
            result.languages[lang_key] = result.languages.get(lang_key, 0) + 1

            if lower_name in _MANIFEST_NAMES:
                result.manifests.append(rel_path)
            if lower_name in _CONFIG_NAMES or lower_name.startswith(".eslintrc"):
                result.config_files.append(rel_path)
            if _is_test_path(rel_path):
                result.test_files.append(rel_path)

    return result
