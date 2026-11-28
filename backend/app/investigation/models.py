"""Structured models for autonomous investigation tasks, budgets, and LLM outputs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.finding import Category, Finding, Severity


class InvestigationEvidenceRef(BaseModel):
    """Source span cited by the LLM to ground a candidate finding."""

    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    excerpt: str = Field(..., min_length=1)


class InvestigationCandidate(BaseModel):
    """Structured defect candidate returned by the LLM."""

    title: str = Field(..., min_length=1, max_length=200)
    severity: Severity
    category: Category
    confidence: float = Field(..., ge=0.0, le=1.0)
    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    root_cause: str = Field(..., min_length=1)
    impact: str = Field(..., min_length=1)
    preconditions: str = Field(default="None identified.")
    counter_evidence: str = Field(default="None identified.")
    suggestion: str = Field(..., min_length=1)
    suggested_diff: Optional[str] = None
    suggested_code: Optional[str] = None
    related_files: list[str] = Field(default_factory=list)
    evidence: list[InvestigationEvidenceRef] = Field(default_factory=list)


class InvestigationResponse(BaseModel):
    """Top-level structured JSON response from Gemini."""

    candidates: list[InvestigationCandidate] = Field(default_factory=list)
    follow_up_queries: list[str] = Field(default_factory=list)


@dataclass
class InvestigationTask:
    """Bounded investigation unit targeting a file, symbol, or static finding."""

    task_id: str
    file_path: str
    query: str
    reason: str
    seed_symbols: list[str] = field(default_factory=list)
    priority: int = 1


@dataclass
class InvestigationBudget:
    """Hard caps on autonomous investigation calls, tokens, and wall time."""

    max_tasks: int = 25
    max_llm_calls: int = 25
    max_expansions_per_task: int = 2
    max_estimated_tokens: int = 250_000
    max_wall_seconds: float = 300.0


@dataclass
class InvestigationResult:
    findings: list[Finding] = field(default_factory=list)
    tasks_planned: int = 0
    tasks_executed: int = 0
    llm_calls_used: int = 0
    estimated_tokens_used: int = 0
    warnings: list[str] = field(default_factory=list)
