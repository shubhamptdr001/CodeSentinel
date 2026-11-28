"""Analyzers package.

Importing this package registers all built-in language analyzers.
"""
from __future__ import annotations

from app.analyzers import registry  # noqa: F401
from app.analyzers.cpp_analyzer import CppAnalyzer
from app.analyzers.java_analyzer import JavaAnalyzer
from app.analyzers.javascript_analyzer import JavaScriptAnalyzer
from app.analyzers.python_analyzer import PythonAnalyzer

registry.register(PythonAnalyzer())
registry.register(CppAnalyzer())
registry.register(JavaAnalyzer())
registry.register(JavaScriptAnalyzer())
