"""Unit tests for the language detection module."""
from __future__ import annotations

import pytest

from app.detection.language_detector import (
    AMBIGUITY_THRESHOLD,
    detect_language,
)
from app.schemas.review import DetectionStatus, SupportedLanguage


# ---------------------------------------------------------------------------
# Explicit language selection
# ---------------------------------------------------------------------------

class TestExplicitSelection:
    def test_explicit_python(self):
        result = detect_language("anything", explicit_language=SupportedLanguage.PYTHON)
        assert result.language == SupportedLanguage.PYTHON
        assert result.status == DetectionStatus.EXPLICIT
        assert result.confidence == 1.0

    def test_explicit_cpp(self):
        result = detect_language("anything", explicit_language=SupportedLanguage.CPP)
        assert result.language == SupportedLanguage.CPP
        assert result.status == DetectionStatus.EXPLICIT

    def test_explicit_java(self):
        result = detect_language("anything", explicit_language=SupportedLanguage.JAVA)
        assert result.language == SupportedLanguage.JAVA
        assert result.status == DetectionStatus.EXPLICIT

    def test_explicit_javascript(self):
        result = detect_language("anything", explicit_language=SupportedLanguage.JAVASCRIPT)
        assert result.language == SupportedLanguage.JAVASCRIPT
        assert result.status == DetectionStatus.EXPLICIT

    def test_explicit_overrides_filename(self):
        # Even if filename says .cpp, explicit python wins
        result = detect_language(
            "int main() {}",
            explicit_language=SupportedLanguage.PYTHON,
            filename="main.cpp",
        )
        assert result.language == SupportedLanguage.PYTHON
        assert result.status == DetectionStatus.EXPLICIT


# ---------------------------------------------------------------------------
# Filename extension detection
# ---------------------------------------------------------------------------

class TestFilenameDetection:
    @pytest.mark.parametrize("filename,expected", [
        ("script.py", SupportedLanguage.PYTHON),
        ("main.cpp", SupportedLanguage.CPP),
        ("Main.java", SupportedLanguage.JAVA),
        ("index.js", SupportedLanguage.JAVASCRIPT),
        ("app.ts", SupportedLanguage.JAVASCRIPT),
        ("app.tsx", SupportedLanguage.JAVASCRIPT),
        ("app.jsx", SupportedLanguage.JAVASCRIPT),
        ("header.hpp", SupportedLanguage.CPP),
        ("Util.mjs", SupportedLanguage.JAVASCRIPT),
    ])
    def test_extension_detection(self, filename: str, expected: SupportedLanguage):
        result = detect_language("some code", filename=filename)
        assert result.language == expected
        assert result.status == DetectionStatus.DETECTED
        assert result.confidence == 0.95

    def test_unknown_extension_falls_through_to_syntax(self):
        result = detect_language(
            "def foo():\n    pass\n",
            filename="script.unknown",
        )
        # Should fall through to syntax detection, not return DETECTED from extension
        assert result.status in (DetectionStatus.DETECTED, DetectionStatus.AMBIGUOUS)


# ---------------------------------------------------------------------------
# Syntax-based detection — positive cases
# ---------------------------------------------------------------------------

PYTHON_CODE = """\
import os
from pathlib import Path

def process_files(directory: str) -> list[Path]:
    result = []
    for item in os.listdir(directory):
        path = Path(directory) / item
        if path.is_file():
            result.append(path)
    return result

if __name__ == "__main__":
    files = process_files(".")
    print(f"Found {len(files)} files")
"""

CPP_CODE = """\
#include <iostream>
#include <vector>
#include <string>

namespace utils {
    std::vector<std::string> split(const std::string& s, char delim) {
        std::vector<std::string> result;
        std::string token;
        for (char c : s) {
            if (c == delim) { result.push_back(token); token.clear(); }
            else { token += c; }
        }
        return result;
    }
}

int main() {
    auto parts = utils::split("hello,world", ',');
    for (const auto& p : parts) std::cout << p << "\\n";
    return 0;
}
"""

JAVA_CODE = """\
import java.util.ArrayList;
import java.util.List;

public class Calculator {
    private int value;

    public Calculator(int initial) {
        this.value = initial;
    }

    public int add(int n) { return this.value + n; }

    public static void main(String[] args) {
        Calculator calc = new Calculator(10);
        System.out.println("Result: " + calc.add(5));
    }
}
"""

JS_CODE = """\
const express = require('express');
const app = express();

app.get('/', (req, res) => {
    const message = "Hello World";
    console.log(message);
    res.send(message);
});

export default app;

async function fetchData(url) {
    const response = await fetch(url);
    return response.json();
}
"""


class TestSyntaxDetection:
    def test_detects_python(self):
        result = detect_language(PYTHON_CODE)
        assert result.language == SupportedLanguage.PYTHON
        assert result.status == DetectionStatus.DETECTED
        assert result.confidence >= AMBIGUITY_THRESHOLD

    def test_detects_cpp(self):
        result = detect_language(CPP_CODE)
        assert result.language == SupportedLanguage.CPP
        assert result.status == DetectionStatus.DETECTED
        assert result.confidence >= AMBIGUITY_THRESHOLD

    def test_detects_java(self):
        result = detect_language(JAVA_CODE)
        assert result.language == SupportedLanguage.JAVA
        assert result.status == DetectionStatus.DETECTED
        assert result.confidence >= AMBIGUITY_THRESHOLD

    def test_detects_javascript(self):
        result = detect_language(JS_CODE)
        assert result.language == SupportedLanguage.JAVASCRIPT
        assert result.status == DetectionStatus.DETECTED
        assert result.confidence >= AMBIGUITY_THRESHOLD


# ---------------------------------------------------------------------------
# Ambiguous / edge cases
# ---------------------------------------------------------------------------

class TestAmbiguousDetection:
    def test_empty_source_is_ambiguous(self):
        result = detect_language("   \n   ")
        assert result.status == DetectionStatus.AMBIGUOUS

    def test_gibberish_is_ambiguous(self):
        result = detect_language("asdfgh qwerty zxcvbn 1234567890")
        assert result.status == DetectionStatus.AMBIGUOUS

    def test_confidence_below_threshold_gives_ambiguous(self):
        # A single very weak signal should not cross the threshold
        result = detect_language("x = 1")
        # This could be Python or JS — either way confidence must be checked
        # We just verify the invariant: AMBIGUOUS iff confidence < threshold
        if result.status == DetectionStatus.AMBIGUOUS:
            assert result.confidence < AMBIGUITY_THRESHOLD
        else:
            assert result.confidence >= AMBIGUITY_THRESHOLD
