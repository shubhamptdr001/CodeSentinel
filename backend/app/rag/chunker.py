"""Semantic-boundary code chunker with metadata preservation and secret redaction."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Optional

from app.parsing.models import ParsedFile
from app.rag.secret_redactor import redact_secrets

CHUNKER_VERSION = "v1"


@dataclass
class CodeChunk:
    chunk_id: str
    review_id: str
    commit_sha: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    symbol: Optional[str]
    parent_symbol: Optional[str]
    imports: list[str] = field(default_factory=list)
    chunk_kind: str = "module"
    content_hash: str = ""
    chunker_version: str = CHUNKER_VERSION
    text: str = ""


def _make_chunk(
    *,
    review_id: str,
    commit_sha: str,
    file_path: str,
    language: str,
    start_line: int,
    end_line: int,
    symbol: Optional[str],
    parent_symbol: Optional[str],
    imports: list[str],
    chunk_kind: str,
    raw_text: str,
) -> CodeChunk:
    safe_text = redact_secrets(raw_text)
    content_hash = hashlib.sha256(safe_text.encode("utf-8")).hexdigest()
    id_seed = f"{review_id}:{commit_sha}:{file_path}:{start_line}:{end_line}:{chunk_kind}"
    chunk_id = hashlib.sha256(id_seed.encode("utf-8")).hexdigest()[:32]
    return CodeChunk(
        chunk_id=chunk_id,
        review_id=review_id,
        commit_sha=commit_sha,
        file_path=file_path,
        language=language,
        start_line=start_line,
        end_line=end_line,
        symbol=symbol,
        parent_symbol=parent_symbol,
        imports=imports,
        chunk_kind=chunk_kind,
        content_hash=content_hash,
        chunker_version=CHUNKER_VERSION,
        text=safe_text,
    )


def chunk_parsed_file(
    parsed_file: ParsedFile,
    source_text: str,
    *,
    review_id: str,
    commit_sha: str,
    max_chunk_lines: int = 80,
) -> list[CodeChunk]:
    """Chunk *source_text* at semantic symbol boundaries, falling back to line windows."""
    lines = source_text.splitlines()
    if not lines:
        return []

    imports = [imp.module for imp in parsed_file.imports]
    chunks: list[CodeChunk] = []

    # Sort symbols by start_line
    ordered_symbols = sorted(parsed_file.symbols, key=lambda s: (s.start_line, s.end_line))

    for sym in ordered_symbols:
        start = max(1, sym.start_line)
        end = min(len(lines), max(sym.end_line, start))
        parent = (
            sym.qualified_name.rsplit(".", 1)[0]
            if "." in sym.qualified_name
            else None
        )

        if (end - start + 1) <= max_chunk_lines:
            snippet = "\n".join(lines[start - 1 : end])
            if snippet.strip():
                chunks.append(
                    _make_chunk(
                        review_id=review_id,
                        commit_sha=commit_sha,
                        file_path=parsed_file.file_path,
                        language=parsed_file.language,
                        start_line=start,
                        end_line=end,
                        symbol=sym.name,
                        parent_symbol=parent,
                        imports=imports,
                        chunk_kind=sym.kind.value,
                        raw_text=snippet,
                    )
                )
        else:
            # Split oversized symbol into overlapping windows
            step = max(max_chunk_lines - 10, 1)
            for win_start in range(start, end + 1, step):
                win_end = min(end, win_start + max_chunk_lines - 1)
                snippet = "\n".join(lines[win_start - 1 : win_end])
                if snippet.strip():
                    chunks.append(
                        _make_chunk(
                            review_id=review_id,
                            commit_sha=commit_sha,
                            file_path=parsed_file.file_path,
                            language=parsed_file.language,
                            start_line=win_start,
                            end_line=win_end,
                            symbol=sym.name,
                            parent_symbol=parent,
                            imports=imports,
                            chunk_kind=sym.kind.value,
                            raw_text=snippet,
                        )
                    )
                if win_end == end:
                    break

    # If no symbols were extracted, chunk by module / line windows
    if not chunks:
        step = max(max_chunk_lines - 10, 1)
        for win_start in range(1, len(lines) + 1, step):
            win_end = min(len(lines), win_start + max_chunk_lines - 1)
            snippet = "\n".join(lines[win_start - 1 : win_end])
            if snippet.strip():
                chunks.append(
                    _make_chunk(
                        review_id=review_id,
                        commit_sha=commit_sha,
                        file_path=parsed_file.file_path,
                        language=parsed_file.language,
                        start_line=win_start,
                        end_line=win_end,
                        symbol=None,
                        parent_symbol=None,
                        imports=imports,
                        chunk_kind="module" if win_start == 1 else "window_fallback",
                        raw_text=snippet,
                    )
                )
            if win_end == len(lines):
                break

    return chunks
