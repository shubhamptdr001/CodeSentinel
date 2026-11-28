"""Tree-sitter based multi-language parser adapter."""
from __future__ import annotations

import ast
from typing import Any, Optional

from app.parsing.lexical_fallback import LexicalFallbackAdapter
from app.parsing.models import CallRef, ImportRef, InheritanceRef, ParsedFile
from app.schemas.review import FileRecord, Symbol, SymbolKind

_CLASS_NODES = {
    "class_definition",
    "class_declaration",
    "interface_declaration",
    "struct_specifier",
    "type_declaration",
}

_FUNC_NODES = {
    "function_definition",
    "function_declaration",
    "method_declaration",
    "method_definition",
    "function_item",
}

_CALL_NODES = {
    "call",
    "call_expression",
    "method_invocation",
}


def _node_text(node: Any, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_name(node: Any, source_bytes: bytes) -> Optional[str]:
    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, source_bytes)
    for child in node.children:
        if child.type in {"identifier", "type_identifier", "property_identifier"}:
            return _node_text(child, source_bytes)
    return None


class TreeSitterAdapter:
    """Extracts symbols, imports, calls, and inheritance via tree-sitter-language-pack."""

    def __init__(self, language: str) -> None:
        self.language = language
        self._fallback = LexicalFallbackAdapter()

    def parse_file(self, file_record: FileRecord, source_text: str) -> ParsedFile:
        try:
            import tree_sitter_language_pack as tlp

            parser = tlp.get_parser(self.language)  # type: ignore[arg-type]
        except Exception:
            if self.language == "python":
                return self._parse_python_ast(file_record, source_text)
            return self._fallback.parse_file(file_record, source_text)

        source_bytes = source_text.encode("utf-8", errors="replace")
        tree = parser.parse(source_bytes)
        root = tree.root_node

        symbols: list[Symbol] = []
        imports: list[ImportRef] = []
        calls: list[CallRef] = []
        inheritances: list[InheritanceRef] = []
        parse_errors: list[str] = []

        def _walk(node: Any, class_scope: Optional[str], func_scope_id: Optional[str]) -> None:
            if node.type == "ERROR" or node.is_missing:
                parse_errors.append(
                    f"Syntax error near line {node.start_point.row + 1}"
                )

            start_line = node.start_point.row + 1
            end_line = max(node.end_point.row + 1, start_line)

            if node.type in _CLASS_NODES:
                name = _extract_name(node, source_bytes)
                if name:
                    qual = f"{class_scope}.{name}" if class_scope else name
                    sym_id = f"{file_record.relative_path}:{qual}:{start_line}"
                    kind = (
                        SymbolKind.INTERFACE
                        if "interface" in node.type
                        else SymbolKind.CLASS
                    )
                    symbols.append(
                        Symbol(
                            symbol_id=sym_id,
                            name=name,
                            qualified_name=qual,
                            kind=kind,
                            file_path=file_record.relative_path,
                            start_line=start_line,
                            end_line=end_line,
                            language=self.language,
                        )
                    )
                    self._extract_inheritance(node, name, start_line, source_bytes, inheritances)
                    for child in node.children:
                        _walk(child, qual, func_scope_id)
                    return

            if node.type in _FUNC_NODES:
                name = _extract_name(node, source_bytes)
                if name:
                    qual = f"{class_scope}.{name}" if class_scope else name
                    sym_id = f"{file_record.relative_path}:{qual}:{start_line}"
                    kind = SymbolKind.METHOD if class_scope else SymbolKind.FUNCTION
                    first_line = _node_text(node, source_bytes).splitlines()[0][:160]
                    symbols.append(
                        Symbol(
                            symbol_id=sym_id,
                            name=name,
                            qualified_name=qual,
                            kind=kind,
                            file_path=file_record.relative_path,
                            start_line=start_line,
                            end_line=end_line,
                            language=self.language,
                            signature=first_line,
                        )
                    )
                    for child in node.children:
                        _walk(child, class_scope, sym_id)
                    return

            if node.type in {
                "import_statement",
                "import_from_statement",
                "import_declaration",
                "preproc_include",
                "use_declaration",
            }:
                imp_text = _node_text(node, source_bytes).strip()
                self._parse_import_text(imp_text, start_line, imports)

            if node.type in _CALL_NODES:
                callee = self._extract_callee(node, source_bytes)
                if callee:
                    calls.append(
                        CallRef(
                            callee_name=callee,
                            line=start_line,
                            caller_symbol_id=func_scope_id,
                        )
                    )

            for child in node.children:
                _walk(child, class_scope, func_scope_id)

        _walk(root, None, None)
        return ParsedFile(
            file_path=file_record.relative_path,
            language=self.language,
            parser_used="tree_sitter",
            symbols=symbols,
            imports=imports,
            calls=calls,
            inheritances=inheritances,
            parse_errors=parse_errors[:20],
        )

    @staticmethod
    def _extract_inheritance(
        node: Any,
        class_name: str,
        line: int,
        source_bytes: bytes,
        out: list[InheritanceRef],
    ) -> None:
        for field_name in ("superclasses", "superclass", "interfaces"):
            sub = node.child_by_field_name(field_name)
            if sub is not None:
                text = _node_text(sub, source_bytes).strip("(): ")
                for part in text.split(","):
                    base = part.strip().split()[-1] if part.strip() else ""
                    if base and base.isidentifier():
                        out.append(InheritanceRef(class_name=class_name, base_name=base, line=line))

    @staticmethod
    def _extract_callee(node: Any, source_bytes: bytes) -> Optional[str]:
        fn_node = node.child_by_field_name("function") or node.child_by_field_name("name")
        if fn_node is None and node.children:
            fn_node = node.children[0]
        if fn_node is None:
            return None
        text = _node_text(fn_node, source_bytes).strip()
        if not text:
            return None
        return text.split(".")[-1].split("::")[-1].strip()

    @staticmethod
    def _parse_import_text(text: str, line: int, out: list[ImportRef]) -> None:
        # Python: from pkg.mod import A, B
        if text.startswith("from "):
            parts = text.split(" import ", 1)
            mod = parts[0][5:].strip()
            names = [n.strip().split(" as ")[0] for n in parts[1].split(",")] if len(parts) > 1 else []
            out.append(ImportRef(module=mod, names=names, line=line, is_relative=mod.startswith(".")))
            return
        # Python/Java/Go: import x.y.z
        if text.startswith("import "):
            rest = text[7:].strip().rstrip(";")
            if " from " in rest:
                names_part, mod_part = rest.split(" from ", 1)
                mod = mod_part.strip().strip("\"'")
                names = [n.strip() for n in names_part.strip("{}").split(",") if n.strip()]
                out.append(ImportRef(module=mod, names=names, line=line, is_relative=mod.startswith(".")))
            else:
                mod = rest.split(" as ")[0].strip().strip("\"'")
                out.append(ImportRef(module=mod, line=line, is_relative=mod.startswith(".")))
            return
        # C++ #include "foo.h"
        if text.startswith("#include"):
            inc = text[8:].strip().strip("\"'<>")
            out.append(ImportRef(module=inc, line=line, is_relative='"' in text))

    def _parse_python_ast(self, file_record: FileRecord, source_text: str) -> ParsedFile:
        symbols: list[Symbol] = []
        imports: list[ImportRef] = []
        calls: list[CallRef] = []
        inheritances: list[InheritanceRef] = []
        parse_errors: list[str] = []

        try:
            tree = ast.parse(source_text)
        except SyntaxError as exc:
            parse_errors.append(f"SyntaxError at line {exc.lineno}: {exc.msg}")
            partial = self._fallback.parse_file(file_record, source_text)
            return ParsedFile(
                file_path=file_record.relative_path,
                language="python",
                parser_used="python_ast",
                symbols=partial.symbols,
                imports=partial.imports,
                calls=partial.calls,
                parse_errors=parse_errors,
            )

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                symbols.append(
                    Symbol(
                        symbol_id=f"{file_record.relative_path}:{node.name}:{node.lineno}",
                        name=node.name,
                        qualified_name=node.name,
                        kind=SymbolKind.CLASS,
                        file_path=file_record.relative_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        language="python",
                    )
                )
                for base in node.bases:
                    if isinstance(base, ast.Name):
                        inheritances.append(
                            InheritanceRef(class_name=node.name, base_name=base.id, line=node.lineno)
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append(
                    Symbol(
                        symbol_id=f"{file_record.relative_path}:{node.name}:{node.lineno}",
                        name=node.name,
                        qualified_name=node.name,
                        kind=SymbolKind.FUNCTION,
                        file_path=file_record.relative_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        language="python",
                    )
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(
                    ImportRef(
                        module=node.module,
                        names=[a.name for a in node.names],
                        line=node.lineno,
                        is_relative=node.level > 0,
                    )
                )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(ImportRef(module=alias.name, line=node.lineno))
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    calls.append(CallRef(callee_name=node.func.id, line=node.lineno))
                elif isinstance(node.func, ast.Attribute):
                    calls.append(CallRef(callee_name=node.func.attr, line=node.lineno))

        return ParsedFile(
            file_path=file_record.relative_path,
            language="python",
            parser_used="python_ast",
            symbols=symbols,
            imports=imports,
            calls=calls,
            inheritances=inheritances,
        )
