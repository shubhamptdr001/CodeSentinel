"""Language parser registry isolating per-file parse failures."""
from __future__ import annotations

from pathlib import Path

from app.core.logging import get_logger
from app.parsing.lexical_fallback import LexicalFallbackAdapter
from app.parsing.models import ParsedFile
from app.parsing.tree_sitter_adapter import TreeSitterAdapter
from app.schemas.review import FileRecord

logger = get_logger(__name__)

_TREE_SITTER_LANGUAGES = {
    "python",
    "javascript",
    "typescript",
    "java",
    "cpp",
    "c",
    "go",
    "rust",
}


class ParserRegistry:
    """Routes FileRecords to Tree-sitter adapters or lexical fallback."""

    def __init__(self) -> None:
        self._adapters: dict[str, TreeSitterAdapter] = {
            lang: TreeSitterAdapter(lang) for lang in _TREE_SITTER_LANGUAGES
        }
        self._fallback = LexicalFallbackAdapter()

    def parse_file(self, file_record: FileRecord, source_text: str) -> ParsedFile:
        lang = file_record.language or "unknown"
        adapter = self._adapters.get(lang)
        try:
            if adapter is not None:
                return adapter.parse_file(file_record, source_text)
            return self._fallback.parse_file(file_record, source_text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Parse failure isolated", path=file_record.relative_path, error=str(exc))
            return ParsedFile(
                file_path=file_record.relative_path,
                language=lang,
                parser_used="error_isolated",
                parse_errors=[f"Parser error: {exc}"],
            )

    def parse_workspace(self, workspace_root: Path, files: list[FileRecord]) -> list[ParsedFile]:
        parsed: list[ParsedFile] = []
        for f in files:
            target = workspace_root / f.relative_path
            try:
                text = target.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                parsed.append(
                    ParsedFile(
                        file_path=f.relative_path,
                        language=f.language or "unknown",
                        parser_used="io_error",
                        parse_errors=[str(exc)],
                    )
                )
                continue
            parsed.append(self.parse_file(f, text))
        return parsed
