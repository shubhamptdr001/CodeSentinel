"""Benchmark dataset for evaluating CodeSentinel across all four languages.

Each BenchmarkCase defines:
- language: SupportedLanguage
- case_id: descriptive identifier
- source_code: input snippet
- expected_issues: list of (category, expected_line) tuples (empty for clean code)
- mock_ai_findings: deterministic AI findings for repeatable CI evaluation
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage


@dataclass
class BenchmarkCase:
    case_id: str
    language: SupportedLanguage
    source_code: str
    expected_issues: list[tuple[Category, int]] = field(default_factory=list)
    mock_ai_findings: list[Finding] = field(default_factory=list)


BENCHMARK_CASES: list[BenchmarkCase] = [
    # --- PYTHON ---
    BenchmarkCase(
        case_id="py_clean",
        language=SupportedLanguage.PYTHON,
        source_code=(
            "def add_numbers(a: int, b: int) -> int:\n"
            "    return a + b\n"
        ),
        expected_issues=[],
        mock_ai_findings=[],
    ),
    BenchmarkCase(
        case_id="py_security_and_bug",
        language=SupportedLanguage.PYTHON,
        source_code=(
            "import subprocess\n"
            "def run_cmd(user_input: str) -> None:\n"
            "    subprocess.run(user_input, shell=True)\n"
        ),
        expected_issues=[(Category.SECURITY, 3)],
        mock_ai_findings=[
            Finding(
                title="Command injection via shell=True",
                severity=Severity.CRITICAL,
                category=Category.SECURITY,
                line=3,
                source=Source.AI_ANALYSIS,
                description="Passing user_input with shell=True allows arbitrary command execution.",
                suggestion="Pass an argument list with shell=False.",
                suggested_code="subprocess.run([user_input], shell=False, check=True)",
            )
        ],
    ),
    # --- C++ ---
    BenchmarkCase(
        case_id="cpp_clean",
        language=SupportedLanguage.CPP,
        source_code=(
            "#include <iostream>\n"
            "int main() {\n"
            "    std::cout << \"ok\\n\";\n"
            "    return 0;\n"
            "}\n"
        ),
        expected_issues=[],
        mock_ai_findings=[],
    ),
    BenchmarkCase(
        case_id="cpp_memory_leak",
        language=SupportedLanguage.CPP,
        source_code=(
            "#include <iostream>\n"
            "void allocate() {\n"
            "    int* ptr = new int(42);\n"
            "    std::cout << *ptr << \"\\n\";\n"
            "}\n"
        ),
        expected_issues=[(Category.BUG, 3)],
        mock_ai_findings=[
            Finding(
                title="Memory leak: raw pointer not freed",
                severity=Severity.HIGH,
                category=Category.BUG,
                line=3,
                source=Source.AI_ANALYSIS,
                description="Allocated int on line 3 is never deleted before returning.",
                suggestion="Use std::unique_ptr<int> or a stack variable.",
                suggested_code="auto ptr = std::make_unique<int>(42);",
            )
        ],
    ),
    # --- JAVA ---
    BenchmarkCase(
        case_id="java_clean",
        language=SupportedLanguage.JAVA,
        source_code=(
            "public class Greeter {\n"
            "    public static String greet(String name) {\n"
            "        return \"Hello, \" + name;\n"
            "    }\n"
            "}\n"
        ),
        expected_issues=[],
        mock_ai_findings=[],
    ),
    BenchmarkCase(
        case_id="java_performance_loop",
        language=SupportedLanguage.JAVA,
        source_code=(
            "public class Builder {\n"
            "    public String join(String[] items) {\n"
            "        String out = \"\";\n"
            "        for (String s : items) {\n"
            "            out += s;\n"
            "        }\n"
            "        return out;\n"
            "    }\n"
            "}\n"
        ),
        expected_issues=[(Category.PERFORMANCE, 5)],
        mock_ai_findings=[
            Finding(
                title="Quadratic string concatenation in loop",
                severity=Severity.MEDIUM,
                category=Category.PERFORMANCE,
                line=5,
                source=Source.AI_ANALYSIS,
                description="Concatenating String with += inside a loop allocates O(n^2) objects.",
                suggestion="Use StringBuilder inside the loop.",
                suggested_code="StringBuilder out = new StringBuilder();",
            )
        ],
    ),
    # --- JAVASCRIPT ---
    BenchmarkCase(
        case_id="js_clean",
        language=SupportedLanguage.JAVASCRIPT,
        source_code=(
            "const sum = (a, b) => a + b;\n"
            "console.log(sum(1, 2));\n"
        ),
        expected_issues=[],
        mock_ai_findings=[],
    ),
    BenchmarkCase(
        case_id="js_security_eval",
        language=SupportedLanguage.JAVASCRIPT,
        source_code=(
            "function parsePayload(raw) {\n"
            "    return eval(raw);\n"
            "}\n"
        ),
        expected_issues=[(Category.SECURITY, 2)],
        mock_ai_findings=[
            Finding(
                title="Code injection via eval()",
                severity=Severity.CRITICAL,
                category=Category.SECURITY,
                line=2,
                source=Source.AI_ANALYSIS,
                description="eval() executes arbitrary JavaScript from raw input.",
                suggestion="Use JSON.parse(raw) for data parsing.",
                suggested_code="return JSON.parse(raw);",
            )
        ],
    ),
]
