"""Provenance-aware cross-file symbol and relationship graph."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from app.parsing.models import ParsedFile
from app.repository.inventory import InventoryResult
from app.schemas.review import Symbol


class EdgeKind(str, Enum):
    IMPORTS = "imports"
    CALLS = "calls"
    INHERITS = "inherits"
    TESTS = "tests"
    CONFIG_FOR = "config_for"


@dataclass
class GraphEdge:
    source_file: str
    target_file: str
    edge_kind: EdgeKind
    confidence: float
    provenance: str
    source_symbol_id: Optional[str] = None
    target_symbol_id: Optional[str] = None
    line: Optional[int] = None


@dataclass
class CodeGraph:
    """Indexed symbols and typed cross-file edges with confidence and provenance."""

    files: dict[str, ParsedFile] = field(default_factory=dict)
    symbols_by_id: dict[str, Symbol] = field(default_factory=dict)
    symbols_by_name: dict[str, list[Symbol]] = field(default_factory=dict)
    edges: list[GraphEdge] = field(default_factory=list)

    def get_definition(self, symbol_name: str) -> list[Symbol]:
        return list(self.symbols_by_name.get(symbol_name, []))

    def get_related_files(self, file_path: str, max_hops: int = 1) -> list[str]:
        visited: set[str] = {file_path}
        frontier: set[str] = {file_path}
        for _ in range(max_hops):
            next_frontier: set[str] = set()
            for edge in self.edges:
                if edge.source_file in frontier and edge.target_file not in visited:
                    visited.add(edge.target_file)
                    next_frontier.add(edge.target_file)
                if edge.target_file in frontier and edge.source_file not in visited:
                    visited.add(edge.source_file)
                    next_frontier.add(edge.source_file)
            frontier = next_frontier
            if not frontier:
                break
        visited.discard(file_path)
        return sorted(visited)

    def get_callers(self, symbol_id: str) -> list[GraphEdge]:
        return [e for e in self.edges if e.edge_kind == EdgeKind.CALLS and e.target_symbol_id == symbol_id]

    def get_callees(self, symbol_id: str) -> list[GraphEdge]:
        return [e for e in self.edges if e.edge_kind == EdgeKind.CALLS and e.source_symbol_id == symbol_id]


def _resolve_import_path(source_file: str, module: str, all_paths: set[str]) -> Optional[str]:
    """Resolve an import module or relative path to a repository file path."""
    # Direct relative path (JS/TS/C++)
    if module.startswith(".") or "/" in module:
        base_dir = Path(source_file).parent
        cleaned = module.lstrip("/")
        candidate_base = (base_dir / cleaned).as_posix() if module.startswith(".") else cleaned
        # Normalize .. segments
        parts: list[str] = []
        for p in candidate_base.split("/"):
            if p in {"", "."}:
                continue
            if p == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(p)
        norm = "/".join(parts)
        for suffix in ("", ".py", ".ts", ".tsx", ".js", ".jsx", ".h", ".hpp", "/index.ts", "/index.js"):
            cand = f"{norm}{suffix}"
            if cand in all_paths:
                return cand

    # Dotted module path (Python/Java)
    dotted = module.replace(".", "/")
    for prefix in ("", "src/"):
        for suffix in (".py", ".java", "/__init__.py"):
            cand = f"{prefix}{dotted}{suffix}"
            if cand in all_paths:
                return cand
    return None


def build_code_graph(
    parsed_files: list[ParsedFile],
    inventory: Optional[InventoryResult] = None,
) -> CodeGraph:
    """Construct a CodeGraph from parsed files and optional inventory metadata."""
    graph = CodeGraph()
    all_paths = {pf.file_path for pf in parsed_files}

    for pf in parsed_files:
        graph.files[pf.file_path] = pf
        for sym in pf.symbols:
            graph.symbols_by_id[sym.symbol_id] = sym
            graph.symbols_by_name.setdefault(sym.name, []).append(sym)

    # 1. Resolve imports -> target files
    imported_files_by_source: dict[str, set[str]] = {}
    for pf in parsed_files:
        for imp in pf.imports:
            target = _resolve_import_path(pf.file_path, imp.module, all_paths)
            if target and target != pf.file_path:
                imported_files_by_source.setdefault(pf.file_path, set()).add(target)
                graph.edges.append(
                    GraphEdge(
                        source_file=pf.file_path,
                        target_file=target,
                        edge_kind=EdgeKind.IMPORTS,
                        confidence=0.92,
                        provenance="resolved_import",
                        line=imp.line,
                    )
                )

    # 2. Resolve calls -> target symbols (prioritize imported files)
    for pf in parsed_files:
        imported_targets = imported_files_by_source.get(pf.file_path, set())
        for call in pf.calls:
            candidates = graph.symbols_by_name.get(call.callee_name, [])
            if not candidates:
                continue
            in_imported = [c for c in candidates if c.file_path in imported_targets]
            if in_imported:
                target_sym = in_imported[0]
                conf, prov = 0.88, "imported_symbol_match"
            elif len(candidates) == 1:
                target_sym = candidates[0]
                conf, prov = 0.65, "unique_repo_symbol_match"
            else:
                continue
            graph.edges.append(
                GraphEdge(
                    source_file=pf.file_path,
                    target_file=target_sym.file_path,
                    source_symbol_id=call.caller_symbol_id,
                    target_symbol_id=target_sym.symbol_id,
                    edge_kind=EdgeKind.CALLS,
                    confidence=conf,
                    provenance=prov,
                    line=call.line,
                )
            )

    # 3. Resolve inheritance -> base class symbols
    for pf in parsed_files:
        for inh in pf.inheritances:
            candidates = graph.symbols_by_name.get(inh.base_name, [])
            if candidates:
                target_sym = candidates[0]
                graph.edges.append(
                    GraphEdge(
                        source_file=pf.file_path,
                        target_file=target_sym.file_path,
                        target_symbol_id=target_sym.symbol_id,
                        edge_kind=EdgeKind.INHERITS,
                        confidence=0.80,
                        provenance="inheritance_match",
                        line=inh.line,
                    )
                )

    # 4. Associate tests with implementation files by naming convention
    if inventory is not None:
        for test_path in inventory.test_files:
            stem = Path(test_path).stem.lower()
            for prefix in ("test_",):
                if stem.startswith(prefix):
                    stem = stem[len(prefix):]
            for suffix in ("_test", ".test", ".spec", "test"):
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
            if not stem:
                continue
            for cand_path in all_paths:
                if cand_path != test_path and Path(cand_path).stem.lower() == stem:
                    graph.edges.append(
                        GraphEdge(
                            source_file=test_path,
                            target_file=cand_path,
                            edge_kind=EdgeKind.TESTS,
                            confidence=0.75,
                            provenance="test_naming_convention",
                        )
                    )

    return graph
