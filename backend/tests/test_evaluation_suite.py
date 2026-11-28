"""Phase 7 evaluation benchmark measuring recall@k, symbol resolution, precision, patch applicability, and latency."""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from app.analysis.registry import AnalyzerRegistry
from app.graph.relationship_graph import build_code_graph
from app.investigation.models import (
    InvestigationCandidate,
    InvestigationEvidenceRef,
    InvestigationResponse,
)
from app.investigation.planner import build_investigation_tasks
from app.investigation.runner import AutonomousInvestigator
from app.parsing.registry import ParserRegistry
from app.rag.chunker import CHUNKER_VERSION, chunk_parsed_file
from app.rag.embeddings import DeterministicHashEmbeddingProvider
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.lexical_store import SQLiteLexicalStore
from app.rag.vector_store import ChromaVectorStore
from app.repository.inventory import inventory_repository
from app.schemas.finding import Category, Severity
from app.validation.finding_validator import validate_findings


def _write_fixture(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def test_evaluation_metrics_on_multi_file_defect_and_clean_fixtures(tmp_path: Path) -> None:
    # 1. Defect fixture (planted cross-file auth bypass + unsafe eval + valid patch)
    defect_repo = tmp_path / "defect_repo"
    defect_files = {
        "src/auth.py": (
            "def verify_token(token: str) -> bool:\n"
            "    if token == 'dev-bypass':\n"
            "        return True\n"
            "    return len(token) == 32\n"
        ),
        "src/api.py": (
            "from src.auth import verify_token\n\n"
            "def handle_request(token: str, expr: str):\n"
            "    if not verify_token(token):\n"
            "        return 401\n"
            "    return eval(expr)\n"
        ),
        "tests/test_auth.py": (
            "from src.auth import verify_token\n\n"
            "def test_rejects_short():\n"
            "    assert verify_token('short') is False\n"
        ),
    }
    _write_fixture(defect_repo, defect_files)

    t0 = time.perf_counter()
    inventory = inventory_repository(defect_repo)
    parser_reg = ParserRegistry()
    parsed = parser_reg.parse_workspace(defect_repo, inventory.files)
    graph = build_code_graph(parsed, inventory=inventory)

    # Symbol resolution rate: verify_token in src/auth.py is linked from src/api.py & tests/test_auth.py
    related_to_api = set(graph.get_related_files("src/api.py", max_hops=1))
    symbol_resolved = "src/auth.py" in related_to_api

    # RAG indexing & recall@k
    review_id = "eval-defect"
    all_chunks = []
    chunks_by_file = {}
    for pf in parsed:
        src = (defect_repo / pf.file_path).read_text(encoding="utf-8")
        ch = chunk_parsed_file(pf, src, review_id=review_id, commit_sha="evalsha123")
        chunks_by_file[pf.file_path] = ch
        all_chunks.extend(ch)

    embedder = DeterministicHashEmbeddingProvider(dim=64)
    vstore = ChromaVectorStore(ephemeral=True, collection_name="eval_suite")
    lstore = SQLiteLexicalStore(":memory:")

    try:
        vstore.upsert_chunks(
            review_id,
            ids=[c.chunk_id for c in all_chunks],
            texts=[c.text for c in all_chunks],
            embeddings=embedder.embed_texts([c.text for c in all_chunks]),
            metadatas=[
                {
                    "file_path": c.file_path,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "symbol": c.symbol or "",
                    "chunk_kind": c.chunk_kind,
                    "commit_sha": c.commit_sha,
                    "embedding_model": embedder.model_name,
                    "chunker_version": CHUNKER_VERSION,
                }
                for c in all_chunks
            ],
        )
        lstore.index_chunks(all_chunks)
        retriever = HybridRetriever(
            embedding_provider=embedder,
            vector_store=vstore,
            lexical_store=lstore,
            code_graph=graph,
            chunks_by_file=chunks_by_file,
        )

        hits = retriever.retrieve(
            review_id,
            "verify_token authentication bypass",
            seed_file="src/api.py",
            seed_symbols=["verify_token"],
            top_k=8,
        )
        hit_files = {h.file_path for h in hits}
        recall_targets = {"src/auth.py", "tests/test_auth.py"}
        recall_at_8 = len(hit_files & recall_targets) / len(recall_targets)

        # Static analysis + Investigation + Validation
        static_summary = AnalyzerRegistry().run_all(defect_repo, inventory.files)
        tasks = build_investigation_tasks(
            inventory.files, parsed, graph, static_summary.findings, max_tasks=5
        )

        valid_auth_patch = (
            "--- a/src/auth.py\n"
            "+++ b/src/auth.py\n"
            "@@ -1,4 +1,2 @@\n"
            " def verify_token(token: str) -> bool:\n"
            "-    if token == 'dev-bypass':\n"
            "-        return True\n"
            "     return len(token) == 32\n"
        )

        class _EvalLLM:
            def is_configured(self) -> bool:
                return True

            def generate_structured(
                self, system_instruction: str, prompt: str, response_schema: type[Any]
            ) -> InvestigationResponse:
                if "src/auth.py" in prompt:
                    return InvestigationResponse(
                        candidates=[
                            InvestigationCandidate(
                                title="Hardcoded authentication bypass in verify_token",
                                severity=Severity.CRITICAL,
                                category=Category.SECURITY,
                                confidence=0.95,
                                file_path="src/auth.py",
                                start_line=2,
                                end_line=3,
                                root_cause="verify_token accepts 'dev-bypass' unconditionally.",
                                impact="Bypasses authentication in src/api.py.",
                                preconditions="Token equals 'dev-bypass'.",
                                counter_evidence="None.",
                                suggestion="Remove hardcoded bypass branch.",
                                suggested_diff=valid_auth_patch,
                                related_files=["src/api.py"],
                                evidence=[
                                    InvestigationEvidenceRef(
                                        file_path="src/auth.py",
                                        start_line=2,
                                        end_line=3,
                                        excerpt="if token == 'dev-bypass':\n        return True",
                                    )
                                ],
                            )
                        ]
                    )
                return InvestigationResponse(candidates=[])

        inv_res = AutonomousInvestigator(
            llm_provider=_EvalLLM(), retriever=retriever
        ).investigate(review_id, tasks)
        val_summary = validate_findings(
            defect_repo, static_summary.findings + inv_res.findings
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        verified = val_summary.verified_findings
        # Line accuracy & precision checks
        auth_findings = [f for f in verified if f.file_path == "src/auth.py" and f.start_line == 2]
        api_eval_findings = [f for f in verified if f.file_path == "src/api.py" and f.start_line == 6]
        patch_applicable = any(f.patch_status == "valid" for f in auth_findings)

        assert symbol_resolved is True
        assert recall_at_8 == 1.0
        assert len(auth_findings) == 1
        assert len(api_eval_findings) >= 1
        assert patch_applicable is True
        assert elapsed_ms < 15_000.0
    finally:
        lstore.close()

    # 2. Clean negative fixture (must yield 0 false positives from static analyzers)
    clean_repo = tmp_path / "clean_repo"
    _write_fixture(
        clean_repo,
        {
            "src/math_utils.py": (
                "def add_numbers(a: int, b: int) -> int:\n"
                '    """Return sum of two integers."""\n'
                "    return a + b\n"
            ),
        },
    )
    clean_inv = inventory_repository(clean_repo)
    clean_static = AnalyzerRegistry().run_all(clean_repo, clean_inv.files)
    assert clean_static.findings == []
