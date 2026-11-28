"""Data models for parsed file ASTs, imports, calls, and inheritance."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.schemas.review import Symbol


@dataclass
class ImportRef:
    module: str
    names: list[str] = field(default_factory=list)
    line: int = 1
    is_relative: bool = False


@dataclass
class CallRef:
    callee_name: str
    line: int
    caller_symbol_id: Optional[str] = None


@dataclass
class InheritanceRef:
    class_name: str
    base_name: str
    line: int


@dataclass
class ParsedFile:
    file_path: str
    language: str
    parser_used: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[ImportRef] = field(default_factory=list)
    calls: list[CallRef] = field(default_factory=list)
    inheritances: list[InheritanceRef] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)
