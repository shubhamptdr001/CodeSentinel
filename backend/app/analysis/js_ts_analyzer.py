"""Built-in JavaScript/TypeScript static security & reliability analyzer (no code execution)."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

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

_RULES: list[tuple[str, re.Pattern[str], str, Severity, Category, str, str, str]] = [
    (
        "js_eval",
        re.compile(r"\b(?:eval|Function)\s*\("),
        "Dynamic code execution via eval() or Function()",
        Severity.HIGH,
        Category.SECURITY,
        "Executing strings as JavaScript via eval() or new Function() enables code injection.",
        "Untrusted input reaching this sink can execute arbitrary JavaScript.",
        "Replace eval()/Function() with safe JSON parsing or explicit dispatch tables.",
    ),
    (
        "js_child_process_exec",
        re.compile(r"\b(?:exec|execSync)\s*\("),
        "Command injection risk via child_process exec/execSync",
        Severity.HIGH,
        Category.SECURITY,
        "exec()/execSync() invokes a shell to run the command string.",
        "Interpolated arguments can inject arbitrary OS commands.",
        "Use execFile() or spawn() with an explicit argument array and shell: false.",
    ),
    (
        "js_dom_xss",
        re.compile(r"(?:dangerouslySetInnerHTML|\.innerHTML\s*=)"),
        "Potential DOM XSS sink (innerHTML / dangerouslySetInnerHTML)",
        Severity.HIGH,
        Category.SECURITY,
        "Direct HTML injection into the DOM bypasses React/browser escaping.",
        "Unsanitized user input rendered here enables Cross-Site Scripting (XSS).",
        "Render plain text or sanitize HTML with DOMPurify before insertion.",
    ),
    (
        "js_tls_insecure",
        re.compile(r"rejectUnauthorized\s*:\s*false"),
        "TLS certificate verification disabled (rejectUnauthorized: false)",
        Severity.HIGH,
        Category.SECURITY,
        "Disabling TLS certificate validation allows man-in-the-middle attacks.",
        "Attackers on the network path can intercept or tamper with encrypted traffic.",
        "Remove rejectUnauthorized: false and configure proper CA certificates.",
    ),
]

_PARAM_ROUTE_RE = re.compile(
    r"""\b(?:router|app)\.(get|post|put|patch|delete)\s*\(\s*['"](/[^'"]*:[A-Za-z0-9_]+[^'"]*)['"]"""
)
_STATIC_ROUTE_RE = re.compile(
    r"""\b(?:router|app)\.(get|post|put|patch|delete)\s*\(\s*['"](/[^:'"]+)['"]"""
)


class JSTSStaticAnalyzer:
    """Detects security and routing defects in JavaScript/TypeScript files without execution."""

    name = "js_ts_security_rules"
    supported_languages: tuple[str, ...] = ("javascript", "typescript")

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
            if f.language not in self.supported_languages:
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
        lines = source.splitlines()
        findings: list[Finding] = []
        param_routes_seen: dict[str, tuple[int, str]] = {}

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith(("//", "/*", "*")):
                continue

            for rule_id, pattern, title, severity, category, rc, imp, sug in _RULES:
                if pattern.search(line):
                    findings.append(
                        self._make_finding(
                            rule_id=rule_id,
                            file_path=file_path,
                            line=idx,
                            title=title,
                            severity=severity,
                            category=category,
                            excerpt=line.strip(),
                            root_cause=rc,
                            impact=imp,
                            suggestion=sug,
                        )
                    )

            # Express route-shadowing check: /:id declared before /static on same HTTP verb
            param_m = _PARAM_ROUTE_RE.search(line)
            if param_m:
                verb, path = param_m.group(1), param_m.group(2)
                param_routes_seen.setdefault(verb, (idx, path))
            else:
                static_m = _STATIC_ROUTE_RE.search(line)
                if static_m:
                    verb, static_path = static_m.group(1), static_m.group(2)
                    if verb in param_routes_seen:
                        p_line, p_path = param_routes_seen[verb]
                        if static_path != "/" and static_path.count("/") == p_path.count("/"):
                            findings.append(
                                self._make_finding(
                                    rule_id="express_route_shadowing",
                                    file_path=file_path,
                                    line=idx,
                                    title=f"Route ordering bug: static route '{static_path}' shadowed by '{p_path}'",
                                    severity=Severity.HIGH,
                                    category=Category.BUG,
                                    excerpt=line.strip(),
                                    root_cause=(
                                        f"Parameterized route '{p_path}' at line {p_line} is registered "
                                        f"before static route '{static_path}' at line {idx}."
                                    ),
                                    impact=f"Requests to '{static_path}' will match '{p_path}' instead.",
                                    suggestion=f"Move the static '{static_path}' route above '{p_path}'.",
                                )
                            )
        return findings

    @staticmethod
    def _make_finding(
        *,
        rule_id: str,
        file_path: str,
        line: int,
        title: str,
        severity: Severity,
        category: Category,
        excerpt: str,
        root_cause: str,
        impact: str,
        suggestion: str,
    ) -> Finding:
        fid = hashlib.sha256(
            f"jsts:{rule_id}:{file_path}:{line}".encode("utf-8")
        ).hexdigest()[:24]
        return Finding(
            finding_id=f"sa-{fid}",
            title=title[:200],
            severity=severity,
            category=category,
            confidence=0.85,
            file_path=file_path,
            start_line=line,
            end_line=line,
            source=FindingSource.STATIC_ANALYSIS,
            root_cause=root_cause,
            impact=impact,
            suggestion=suggestion,
            evidence=[
                Evidence(
                    evidence_id=f"ev-{fid[:16]}",
                    file_path=file_path,
                    start_line=line,
                    end_line=line,
                    excerpt=redact_secrets(excerpt) or title,
                    source=FindingSource.STATIC_ANALYSIS,
                )
            ],
            verification_status=VerificationStatus.VERIFIED,
        )
