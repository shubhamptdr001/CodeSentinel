"""Generic lexical fallback parser for unknown or unsupported languages."""
from __future__ import annotations

import re

from app.parsing.models import CallRef, ImportRef, ParsedFile
from app.schemas.review import FileRecord, Symbol, SymbolKind

_DEF_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+|async\s+|export\s+|static\s+)*"
    r"(?:def|fn|func|function|class|struct|interface|type)\s+([A-Za-z_]\w*)"
)
_TYPED_FN_RE = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+|static\s+|virtual\s+|inline\s+)*"
    r"[A-Za-z_][\w:<>\[\]*&]*\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:\{|const|$)"
)
_IMPORT_FROM_RE = re.compile(r"^\s*import\s+.*?\bfrom\s+[\"'`]([^\"'`]+)")
_IMPORT_RE = re.compile(r"^\s*(?:import|from|use|require|#include)\s+[\"'<]?([A-Za-z0-9_./:-]+)")
_CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(")


class LexicalFallbackAdapter:
    """Best-effort regex/lexical symbol and reference extractor."""

    def parse_file(self, file_record: FileRecord, source_text: str) -> ParsedFile:
        lang = file_record.language or "unknown"
        symbols: list[Symbol] = []
        imports: list[ImportRef] = []
        calls: list[CallRef] = []

        for idx, line in enumerate(source_text.splitlines(), start=1):
            m_def = _DEF_RE.match(line) or _TYPED_FN_RE.match(line)
            if m_def and m_def.group(1) not in {"if", "for", "while", "switch", "catch", "return"}:
                name = m_def.group(1)
                kind = (
                    SymbolKind.CLASS
                    if any(k in line for k in ("class ", "struct ", "interface "))
                    else SymbolKind.FUNCTION
                )
                symbols.append(
                    Symbol(
                        symbol_id=f"{file_record.relative_path}:{name}:{idx}",
                        name=name,
                        qualified_name=name,
                        kind=kind,
                        file_path=file_record.relative_path,
                        start_line=idx,
                        end_line=idx,
                        language=lang,
                    )
                )
                continue

            m_imp_from = _IMPORT_FROM_RE.match(line)
            if m_imp_from:
                mod = m_imp_from.group(1)
                imports.append(ImportRef(module=mod, line=idx, is_relative=mod.startswith(".")))
                continue

            m_imp = _IMPORT_RE.match(line)
            if m_imp:
                mod = m_imp.group(1)
                imports.append(ImportRef(module=mod, line=idx, is_relative=mod.startswith(".")))

            for m_call in _CALL_RE.finditer(line):
                callee = m_call.group(1)
                if callee not in {"if", "for", "while", "switch", "catch", "return"}:
                    calls.append(CallRef(callee_name=callee, line=idx))

        return ParsedFile(
            file_path=file_record.relative_path,
            language=lang,
            parser_used="lexical_fallback",
            symbols=symbols,
            imports=imports,
            calls=calls,
        )
