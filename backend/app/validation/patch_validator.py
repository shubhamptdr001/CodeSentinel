"""Disposable-copy unified diff validator (never mutates original checkout)."""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from typing import Optional

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class PatchValidationResult:
    status: str  # "valid", "invalid", "not_provided"
    applied_files: tuple[str, ...] = ()
    reason: Optional[str] = None


def _is_safe_rel_path(raw_path: str) -> Optional[str]:
    cleaned = raw_path.strip()
    if cleaned.startswith(("a/", "b/")):
        cleaned = cleaned[2:]
    if not cleaned or cleaned == "/dev/null":
        return None
    if cleaned.startswith(("/", "\\")) or ":" in cleaned.split("/")[0]:
        return None
    norm = cleaned.replace("\\", "/")
    parts = PurePosixPath(norm).parts
    if any(part in ("..", "") for part in parts):
        return None
    return "/".join(parts)


def _parse_unified_diff(diff_text: str) -> list[tuple[str, list[tuple[int, int, list[str]]]]]:
    """Parse unified diff into [(rel_path, [(old_start, old_count, hunk_lines), ...]), ...]."""
    lines = diff_text.splitlines()
    file_patches: list[tuple[str, list[tuple[int, int, list[str]]]]] = []
    current_path: Optional[str] = None
    current_hunks: list[tuple[int, int, list[str]]] = []
    i = 0

    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            i += 1
            continue
        if line.startswith("+++ "):
            if current_path is not None and current_hunks:
                file_patches.append((current_path, current_hunks))
                current_hunks = []
            raw_target = line[4:].split("\t")[0].strip()
            safe = _is_safe_rel_path(raw_target)
            if safe is None:
                raise ValueError(f"Unsafe or invalid target path in patch: {raw_target!r}")
            current_path = safe
            i += 1
            continue
        m = _HUNK_RE.match(line)
        if m:
            if current_path is None:
                raise ValueError("Unified diff hunk encountered before +++ file header.")
            old_start = int(m.group(1))
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            hunk_lines: list[str] = []
            i += 1
            while i < len(lines):
                hl = lines[i]
                if hl.startswith(("+++ ", "--- ", "@@ ")):
                    break
                if hl.startswith((" ", "+", "-", "\\")):
                    hunk_lines.append(hl)
                elif hl == "":
                    hunk_lines.append(" ")
                else:
                    break
                i += 1
            current_hunks.append((old_start, old_count, hunk_lines))
            continue
        i += 1

    if current_path is not None and current_hunks:
        file_patches.append((current_path, current_hunks))

    if not file_patches:
        raise ValueError("No valid unified diff hunks found.")
    return file_patches


def _apply_hunks(original_lines: list[str], hunks: list[tuple[int, int, list[str]]]) -> list[str]:
    result: list[str] = []
    cursor = 0  # 0-based index in original_lines

    for old_start, _old_count, hunk_lines in hunks:
        target_idx = max(0, old_start - 1)
        if target_idx < cursor:
            raise ValueError("Overlapping or out-of-order hunks in diff.")
        if target_idx > len(original_lines):
            raise ValueError(f"Hunk start line {old_start} exceeds file length {len(original_lines)}.")

        result.extend(original_lines[cursor:target_idx])
        idx = target_idx

        for hl in hunk_lines:
            if hl.startswith("\\"):
                continue
            prefix = hl[0]
            content = hl[1:]
            if prefix == " ":
                if idx >= len(original_lines) or original_lines[idx] != content:
                    raise ValueError(f"Context mismatch at line {idx + 1}.")
                result.append(original_lines[idx])
                idx += 1
            elif prefix == "-":
                if idx >= len(original_lines) or original_lines[idx] != content:
                    raise ValueError(f"Deletion mismatch at line {idx + 1}.")
                idx += 1
            elif prefix == "+":
                result.append(content)
        cursor = idx

    result.extend(original_lines[cursor:])
    return result


def validate_suggested_diff(
    workspace_root: Path,
    suggested_diff: Optional[str],
    *,
    default_file_path: Optional[str] = None,
) -> PatchValidationResult:
    """Validate *suggested_diff* on a disposable temp copy without touching *workspace_root*."""
    if not suggested_diff or not suggested_diff.strip():
        return PatchValidationResult(status="not_provided")

    root_resolved = workspace_root.resolve()
    try:
        patches = _parse_unified_diff(suggested_diff)
    except ValueError as exc:
        return PatchValidationResult(status="invalid", reason=str(exc))

    with tempfile.TemporaryDirectory(prefix="cs_patch_val_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        applied: list[str] = []
        for rel_path, hunks in patches:
            if default_file_path and len(patches) == 1 and rel_path != default_file_path:
                # Allow if explicitly targeting a real repo file, but still verify containment
                pass
            src_file = (root_resolved / rel_path).resolve()
            if not src_file.is_relative_to(root_resolved) or not src_file.is_file():
                return PatchValidationResult(
                    status="invalid",
                    reason=f"Target file does not exist in pinned repository: {rel_path}",
                )

            copy_file = tmp_root / rel_path
            copy_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, copy_file)

            orig_lines = copy_file.read_text(encoding="utf-8", errors="replace").splitlines()
            try:
                patched_lines = _apply_hunks(orig_lines, hunks)
            except ValueError as exc:
                return PatchValidationResult(status="invalid", reason=str(exc))

            patched_text = "\n".join(patched_lines) + ("\n" if patched_lines else "")
            copy_file.write_text(patched_text, encoding="utf-8")

            if rel_path.endswith(".py"):
                try:
                    ast.parse(patched_text, filename=rel_path)
                except SyntaxError as exc:
                    return PatchValidationResult(
                        status="invalid",
                        reason=f"Patched Python file has syntax error: {exc}",
                    )
            applied.append(rel_path)

    return PatchValidationResult(status="valid", applied_files=tuple(applied))
