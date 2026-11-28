"""Bounded investigation task planner prioritizing high-risk and high-centrality files."""
from __future__ import annotations

import hashlib

from app.graph.relationship_graph import CodeGraph
from app.investigation.models import InvestigationTask
from app.parsing.models import ParsedFile
from app.schemas.finding import Finding
from app.schemas.review import CoverageTier, FileRecord

_HIGH_RISK_KEYWORDS = (
    "auth",
    "token",
    "jwt",
    "oauth",
    "session",
    "login",
    "api",
    "route",
    "handler",
    "controller",
    "service",
    "db",
    "sql",
    "query",
    "exec",
    "cmd",
    "upload",
    "webhook",
    "crypto",
    "secret",
    "permission",
    "middleware",
)


def build_investigation_tasks(
    files: list[FileRecord],
    parsed_files: list[ParsedFile],
    code_graph: CodeGraph,
    static_findings: list[Finding],
    *,
    max_tasks: int = 25,
) -> list[InvestigationTask]:
    """Create a prioritized, bounded list of investigation tasks."""
    parsed_by_path = {pf.file_path: pf for pf in parsed_files}
    static_by_file: dict[str, list[Finding]] = {}
    for sf in static_findings:
        static_by_file.setdefault(sf.file_path, []).append(sf)

    scored: list[tuple[int, FileRecord]] = []
    for f in files:
        if f.coverage_tier == CoverageTier.INVENTORY_ONLY:
            continue
        lower_path = f.relative_path.lower()
        is_test = "test" in lower_path.split("/")[-1] or lower_path.startswith("tests/")
        score = 0
        if f.relative_path in static_by_file:
            score += 100 + 10 * len(static_by_file[f.relative_path])
        if any(kw in lower_path for kw in _HIGH_RISK_KEYWORDS):
            score += 40
        dependents = len(code_graph.get_related_files(f.relative_path, max_hops=1))
        score += min(30, dependents * 10)
        if f.coverage_tier == CoverageTier.DEEP:
            score += 10
        if is_test:
            score -= 50
        scored.append((score, f))

    scored.sort(key=lambda item: (-item[0], item[1].relative_path))

    tasks: list[InvestigationTask] = []
    for priority_score, f in scored[:max_tasks]:
        pf = parsed_by_path.get(f.relative_path)
        seed_symbols = [s.name for s in (pf.symbols[:8] if pf else [])]
        static_hits = static_by_file.get(f.relative_path, [])
        if static_hits:
            titles = "; ".join(h.title for h in static_hits[:3])
            query = f"Investigate {f.relative_path} and related callers/callees around: {titles}"
            reason = "static_finding_followup"
        else:
            sym_hint = ", ".join(seed_symbols[:4]) or f.relative_path
            query = f"Audit {f.relative_path} ({sym_hint}) for security, correctness, and cross-file contract bugs"
            reason = "high_risk_or_central_file"

        tid = hashlib.sha256(f"{f.relative_path}:{reason}".encode("utf-8")).hexdigest()[:16]
        tasks.append(
            InvestigationTask(
                task_id=f"inv-{tid}",
                file_path=f.relative_path,
                query=query,
                reason=reason,
                seed_symbols=seed_symbols,
                priority=priority_score,
            )
        )
    return tasks
