"""Built-in Python AST security & bug analyzer (never executes repository code)."""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from app.rag.secret_redactor import redact_secrets
from app.schemas.finding import (
    Category,
    Evidence,
    Finding,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.schemas.review import FileRecord


class PythonASTSecurityAnalyzer:
    """Detects high-signal security & reliability anti-patterns via Python AST."""

    name = "python_ast_rules"
    supported_languages: tuple[str, ...] = ("python",)

    def is_available(self) -> bool:
        return True

    def analyze_workspace(
        self,
        workspace_root: Path,
        files: list[FileRecord],
    ) -> list[Finding]:
        findings: list[Finding] = []
        root_resolved = workspace_root.resolve()
        for f in files:
            if f.language != "python":
                continue
            target = (workspace_root / f.relative_path).resolve()
            if not target.is_relative_to(root_resolved) or not target.is_file():
                continue
            try:
                source = target.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            findings.extend(self.analyze_source(f.relative_path, source))
        return findings

    def analyze_source(self, file_path: str, source: str) -> list[Finding]:
        try:
            tree = ast.parse(source, filename=file_path)
        except SyntaxError:
            return []

        lines = source.splitlines()
        findings: list[Finding] = []

        def _add(
            *,
            rule: str,
            title: str,
            severity: Severity,
            category: Category,
            node: ast.AST,
            root_cause: str,
            impact: str,
            suggestion: str,
            confidence: float = 0.9,
        ) -> None:
            start = max(1, getattr(node, "lineno", 1))
            end = max(start, getattr(node, "end_lineno", start) or start)
            snippet = "\n".join(lines[start - 1 : end]).strip() or title
            excerpt = redact_secrets(snippet)
            fid = hashlib.sha256(
                f"ast:{rule}:{file_path}:{start}".encode("utf-8")
            ).hexdigest()[:24]
            findings.append(
                Finding(
                    finding_id=f"sa-{fid}",
                    title=title[:200],
                    severity=severity,
                    category=category,
                    confidence=confidence,
                    file_path=file_path,
                    start_line=start,
                    end_line=end,
                    source=FindingSource.STATIC_ANALYSIS,
                    root_cause=root_cause,
                    impact=impact,
                    suggestion=suggestion,
                    evidence=[
                        Evidence(
                            evidence_id=f"ev-{fid[:16]}",
                            file_path=file_path,
                            start_line=start,
                            end_line=end,
                            excerpt=excerpt,
                            source=FindingSource.STATIC_ANALYSIS,
                        )
                    ],
                    verification_status=VerificationStatus.VERIFIED,
                )
            )

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                call_name = _call_name(node.func)
                if call_name in {"eval", "exec"}:
                    _add(
                        rule=f"unsafe_{call_name}",
                        title=f"Arbitrary code execution via {call_name}()",
                        severity=Severity.HIGH,
                        category=Category.SECURITY,
                        node=node,
                        root_cause=f"Direct call to built-in {call_name}() executes dynamic strings as Python code.",
                        impact="Untrusted input reaching this call allows remote code execution.",
                        suggestion=f"Replace {call_name}() with ast.literal_eval() or an explicit parser.",
                    )
                elif call_name.startswith("subprocess.") and any(
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                ):
                    _add(
                        rule="subprocess_shell_true",
                        title="Command injection risk: subprocess called with shell=True",
                        severity=Severity.HIGH,
                        category=Category.SECURITY,
                        node=node,
                        root_cause="subprocess invocation passes shell=True, invoking a system shell.",
                        impact="Any interpolated argument can inject arbitrary shell commands.",
                        suggestion="Pass an argument list with shell=False.",
                    )
                elif call_name in {"pickle.loads", "pickle.load"}:
                    _add(
                        rule="unsafe_pickle",
                        title=f"Unsafe deserialization via {call_name}()",
                        severity=Severity.MEDIUM,
                        category=Category.SECURITY,
                        node=node,
                        root_cause="pickle deserialization executes arbitrary object constructors.",
                        impact="Untrusted payloads can trigger arbitrary code execution.",
                        suggestion="Use JSON or another safe data-only serialization format.",
                    )
                elif call_name == "yaml.load" and not any(
                    kw.arg == "Loader" for kw in node.keywords
                ):
                    _add(
                        rule="unsafe_yaml_load",
                        title="Unsafe YAML deserialization without SafeLoader",
                        severity=Severity.HIGH,
                        category=Category.SECURITY,
                        node=node,
                        root_cause="yaml.load() called without an explicit SafeLoader.",
                        impact="Malicious YAML tags can instantiate arbitrary Python objects.",
                        suggestion="Use yaml.safe_load() or pass Loader=yaml.SafeLoader.",
                    )
                elif call_name in {"hashlib.md5", "hashlib.sha1"}:
                    _add(
                        rule="weak_hash",
                        title=f"Weak cryptographic hash algorithm ({call_name})",
                        severity=Severity.MEDIUM,
                        category=Category.SECURITY,
                        node=node,
                        root_cause=f"{call_name} is collision-prone for security-sensitive hashing.",
                        impact="Weakens integrity or credential verification if used for security.",
                        suggestion="Use hashlib.sha256() or a dedicated KDF for passwords.",
                        confidence=0.75,
                    )
            elif isinstance(node, ast.ExceptHandler) and node.type is None:
                _add(
                    rule="bare_except",
                    title="Bare except clause catches BaseException",
                    severity=Severity.MEDIUM,
                    category=Category.BUG,
                    node=node,
                    root_cause="Bare `except:` catches KeyboardInterrupt, SystemExit, and masks bugs.",
                    impact="Hides unexpected runtime failures and interferes with cancellation.",
                    suggestion="Catch specific exception classes (e.g. `except ValueError:`).",
                    confidence=0.85,
                )

        return findings


def _call_name(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        prefix = _call_name(func.value)
        return f"{prefix}.{func.attr}" if prefix else func.attr
    return ""
