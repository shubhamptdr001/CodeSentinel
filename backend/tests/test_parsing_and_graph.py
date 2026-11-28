"""Tests for Phase 2 multi-language parsing and cross-file relationship graph."""
from __future__ import annotations

from pathlib import Path

from app.graph.relationship_graph import EdgeKind, build_code_graph
from app.parsing.registry import ParserRegistry
from app.repository.inventory import inventory_repository
from app.schemas.review import CoverageTier, FileRecord, SymbolKind


class TestParserRegistry:
    def test_parses_python_javascript_java_cpp_with_line_spans(self):
        reg = ParserRegistry()

        py = reg.parse_file(
            FileRecord(relative_path="app.py", language="python", coverage_tier=CoverageTier.DEEP, size_bytes=100),
            "import os\n\nclass Service:\n    def run(self):\n        return helper()\n",
        )
        assert py.parser_used in {"tree_sitter", "python_ast"}
        assert any(s.name == "Service" and s.kind == SymbolKind.CLASS and s.start_line == 3 for s in py.symbols)
        assert any(s.name == "run" and s.start_line == 4 for s in py.symbols)
        assert any(c.callee_name == "helper" and c.line == 5 for c in py.calls)

        js = reg.parse_file(
            FileRecord(relative_path="index.js", language="javascript", coverage_tier=CoverageTier.DEEP, size_bytes=100),
            "import { auth } from './auth';\nexport function start() {\n  return auth();\n}\n",
        )
        assert js.parser_used in {"tree_sitter", "lexical_fallback"}
        assert any(s.name == "start" and s.start_line == 2 for s in js.symbols)
        assert any(i.module == "./auth" for i in js.imports)

        java = reg.parse_file(
            FileRecord(relative_path="App.java", language="java", coverage_tier=CoverageTier.DEEP, size_bytes=100),
            "import java.util.List;\npublic class App {\n  public void run() {}\n}\n",
        )
        assert java.parser_used in {"tree_sitter", "lexical_fallback"}
        assert any(s.name == "App" and s.kind == SymbolKind.CLASS for s in java.symbols)

        cpp = reg.parse_file(
            FileRecord(relative_path="main.cpp", language="cpp", coverage_tier=CoverageTier.DEEP, size_bytes=100),
            '#include "util.h"\nint compute() {\n  return 42;\n}\n',
        )
        assert cpp.parser_used in {"tree_sitter", "lexical_fallback"}
        assert any(s.name == "compute" and s.start_line == 2 for s in cpp.symbols)
        assert any(i.module == "util.h" for i in cpp.imports)

    def test_partial_parse_records_syntax_errors_without_crashing(self):
        reg = ParserRegistry()
        broken = reg.parse_file(
            FileRecord(relative_path="broken.py", language="python", coverage_tier=CoverageTier.DEEP, size_bytes=50),
            "def valid_fn():\n    return 1\n\ndef broken_fn(:\n    pass\n",
        )
        assert broken.parse_errors
        assert any(s.name == "valid_fn" for s in broken.symbols)

    def test_unknown_language_uses_lexical_fallback(self):
        reg = ParserRegistry()
        rec = FileRecord(relative_path="script.custom", language="customlang", coverage_tier=CoverageTier.INVENTORY_ONLY, size_bytes=50)
        parsed = reg.parse_file(rec, "import helper\nfunction doWork() {\n  runTask()\n}\n")
        assert parsed.parser_used == "lexical_fallback"
        assert any(s.name == "doWork" for s in parsed.symbols)
        assert any(i.module == "helper" for i in parsed.imports)


class TestCrossFileGraph:
    def test_cross_file_resolution_traverses_definition_callers_and_tests(self, tmp_path: Path):
        (tmp_path / "src").mkdir()
        (tmp_path / "tests").mkdir()

        (tmp_path / "src" / "auth.py").write_text(
            "def verify_token(token: str) -> bool:\n"
            "    return bool(token)\n",
            encoding="utf-8",
        )
        (tmp_path / "src" / "api.py").write_text(
            "from src.auth import verify_token\n\n"
            "def handle_request(tok: str) -> bool:\n"
            "    return verify_token(tok)\n",
            encoding="utf-8",
        )
        (tmp_path / "tests" / "test_auth.py").write_text(
            "from src.auth import verify_token\n\n"
            "def test_verify():\n"
            "    assert verify_token('abc')\n",
            encoding="utf-8",
        )

        inv = inventory_repository(tmp_path)
        reg = ParserRegistry()
        parsed = reg.parse_workspace(tmp_path, inv.files)
        graph = build_code_graph(parsed, inv)

        defs = graph.get_definition("verify_token")
        assert len(defs) == 1
        verify_sym = defs[0]
        assert verify_sym.file_path == "src/auth.py"
        assert verify_sym.start_line == 1

        # Imports edge api.py -> auth.py
        assert any(
            e.edge_kind == EdgeKind.IMPORTS
            and e.source_file == "src/api.py"
            and e.target_file == "src/auth.py"
            for e in graph.edges
        )

        # Callers of verify_token include api.py and test_auth.py
        callers = graph.get_callers(verify_sym.symbol_id)
        assert {c.source_file for c in callers} >= {"src/api.py", "tests/test_auth.py"}

        # Test association test_auth.py -> auth.py
        assert any(
            e.edge_kind == EdgeKind.TESTS
            and e.source_file == "tests/test_auth.py"
            and e.target_file == "src/auth.py"
            for e in graph.edges
        )

        related = graph.get_related_files("src/auth.py", max_hops=1)
        assert "src/api.py" in related
        assert "tests/test_auth.py" in related
