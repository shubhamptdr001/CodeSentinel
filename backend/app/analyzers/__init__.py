"""Analyzers package.

Import and register all analyzers here so that importing this package
is sufficient to populate the registry.

Phase 3 will add the real analyzer implementations. For Phase 2, we
register stub analyzers that report themselves as available but return
no findings — this lets us wire the registry and test it without
the actual static-analysis tools being installed.
"""
from __future__ import annotations

from app.analyzers import registry  # noqa: F401 — re-exported for convenience

# Phase 3 will replace these stubs with real implementations:
# from app.analyzers.python_analyzer import PythonAnalyzer
# from app.analyzers.cpp_analyzer import CppAnalyzer
# from app.analyzers.java_analyzer import JavaAnalyzer
# from app.analyzers.javascript_analyzer import JavaScriptAnalyzer
# registry.register(PythonAnalyzer())
# registry.register(CppAnalyzer())
# registry.register(JavaAnalyzer())
# registry.register(JavaScriptAnalyzer())
