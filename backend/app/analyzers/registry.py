"""Analyzer registry.

Maps language identifiers to analyzer class instances.
Adding a new language requires:
  1. Creating a new analyzer class in app/analyzers/<language>_analyzer.py
  2. Registering it here with register().

No other module should contain language-specific dispatch logic.
"""
from __future__ import annotations

import logging
from typing import Optional

from app.analyzers.base import BaseAnalyzer
from app.schemas.review import SupportedLanguage

logger = logging.getLogger(__name__)

_registry: dict[SupportedLanguage, BaseAnalyzer] = {}


def register(analyzer: BaseAnalyzer) -> None:
    """Register an analyzer instance for its declared language."""
    _registry[analyzer.language] = analyzer
    logger.debug("Registered analyzer for language: %s", analyzer.language.value)


def get(language: SupportedLanguage) -> Optional[BaseAnalyzer]:
    """Return the registered analyzer for *language*, or None if not registered."""
    return _registry.get(language)


def available_languages() -> list[SupportedLanguage]:
    """Return the list of languages with registered analyzers."""
    return list(_registry.keys())


def is_registered(language: SupportedLanguage) -> bool:
    """Return True if *language* has a registered analyzer."""
    return language in _registry
