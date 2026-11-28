"""Built-in multi-language static security analyzer for Java, C/C++, Go, and Rust."""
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

_LANG_RULES: dict[
    str, list[tuple[str, re.Pattern[str], str, Severity, Category, str, str, str]]
] = {
    "c": [
        (
            "c_unsafe_string_fn",
            re.compile(r"\b(?:strcpy|strcat|sprintf|gets)\s*\("),
            "Unbounded C string function (buffer overflow risk)",
            Severity.HIGH,
            Category.SECURITY,
            "Unbounded string copy/formatting functions do not check destination buffer size.",
            "Can cause stack/heap buffer overflows and memory corruption.",
            "Replace with bounded alternatives such as strncpy(), strncat(), snprintf(), or fgets().",
        ),
        (
            "c_system_call",
            re.compile(r"\bsystem\s*\("),
            "Command injection risk via system()",
            Severity.HIGH,
            Category.SECURITY,
            "system() passes the command string to /bin/sh or cmd.exe.",
            "Untrusted input can execute arbitrary shell commands.",
            "Use execve()/posix_spawn() with explicit argument arrays.",
        ),
    ],
    "java": [
        (
            "java_runtime_exec",
            re.compile(r"Runtime\.getRuntime\(\)\.exec\s*\("),
            "OS command execution via Runtime.getRuntime().exec()",
            Severity.HIGH,
            Category.SECURITY,
            "Runtime.exec() can introduce command injection if arguments are concatenated.",
            "Untrusted input may execute arbitrary OS commands.",
            "Use ProcessBuilder with an explicit argument list and input validation.",
        ),
        (
            "java_object_input_stream",
            re.compile(r"\bnew\s+ObjectInputStream\s*\("),
            "Unsafe Java deserialization via ObjectInputStream",
            Severity.HIGH,
            Category.SECURITY,
            "Deserializing untrusted streams with ObjectInputStream can instantiate gadget chains.",
            "May lead to remote code execution on untrusted input.",
            "Use JSON/Protobuf or configure an ObjectInputFilter allowlist.",
        ),
    ],
    "go": [
        (
            "go_tls_insecure",
            re.compile(r"InsecureSkipVerify\s*:\s*true"),
            "TLS certificate verification disabled (InsecureSkipVerify: true)",
            Severity.HIGH,
            Category.SECURITY,
            "Skipping TLS verification disables server identity checks.",
            "Exposes connections to man-in-the-middle interception.",
            "Remove InsecureSkipVerify: true and trust the expected CA certificate.",
        ),
        (
            "go_shell_exec",
            re.compile(r"""exec\.Command\s*\(\s*["'](?:sh|bash|cmd)["']"""),
            "Shell invocation via exec.Command",
            Severity.MEDIUM,
            Category.SECURITY,
            "Invoking a shell interpreter via exec.Command increases injection risk.",
            "Interpolated command strings can execute unintended shell commands.",
            "Invoke the target binary directly with exec.Command(bin, arg1, arg2).",
        ),
    ],
    "rust": [
        (
            "rust_unsafe_block",
            re.compile(r"\bunsafe\s*\{"),
            "Unsafe Rust block requires manual memory-safety audit",
            Severity.LOW,
            Category.SECURITY,
            "unsafe blocks bypass Rust's compile-time memory and thread safety guarantees.",
            "Bugs inside unsafe blocks can cause undefined behavior or memory corruption.",
            "Minimize unsafe scope and document safety invariants.",
        ),
    ],
}
_LANG_RULES["cpp"] = _LANG_RULES["c"]


class MultiLangStaticAnalyzer:
    """Built-in pattern analyzer for Java, C, C++, Go, and Rust (no execution)."""

    name = "multilang_security_rules"
    supported_languages: tuple[str, ...] = ("java", "c", "cpp", "go", "rust")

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
            lang = f.language or ""
            if lang not in _LANG_RULES:
                continue
            target = (workspace_root / f.relative_path).resolve()
            if not target.is_relative_to(root_resolved) or not target.is_file():
                continue
            try:
                source = target.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            findings.extend(self.analyze_source(f.relative_path, lang, source))
        return findings

    def analyze_source(self, file_path: str, language: str, source: str) -> list[Finding]:
        rules = _LANG_RULES.get(language, [])
        if not rules:
            return []

        findings: list[Finding] = []
        for idx, line in enumerate(source.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith(("//", "/*", "*")):
                continue
            for rule_id, pattern, title, severity, category, rc, imp, sug in rules:
                if pattern.search(line):
                    fid = hashlib.sha256(
                        f"ml:{rule_id}:{file_path}:{idx}".encode("utf-8")
                    ).hexdigest()[:24]
                    findings.append(
                        Finding(
                            finding_id=f"sa-{fid}",
                            title=title[:200],
                            severity=severity,
                            category=category,
                            confidence=0.82,
                            file_path=file_path,
                            start_line=idx,
                            end_line=idx,
                            source=FindingSource.STATIC_ANALYSIS,
                            root_cause=rc,
                            impact=imp,
                            suggestion=sug,
                            evidence=[
                                Evidence(
                                    evidence_id=f"ev-{fid[:16]}",
                                    file_path=file_path,
                                    start_line=idx,
                                    end_line=idx,
                                    excerpt=redact_secrets(stripped) or title,
                                    source=FindingSource.STATIC_ANALYSIS,
                                )
                            ],
                            verification_status=VerificationStatus.VERIFIED,
                        )
                    )
        return findings
