"""Tests for Phase 1 repository file inventory and exclusion policy."""
from __future__ import annotations

from pathlib import Path

from app.repository.inventory import inventory_repository
from app.schemas.review import CoverageTier


def test_inventory_classifies_languages_manifests_tests_and_exclusions(tmp_path: Path):
    # Eligible files
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (tmp_path / "src" / "index.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "src" / "lib.go").write_text("package main\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("def test_ok(): pass\n", encoding="utf-8")

    # Excluded files & directories
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "pkg.js").write_text("console.log(1)\n", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "data.bin").write_bytes(b"abc\x00def")
    (tmp_path / "bundle.min.js").write_text("var a=1;", encoding="utf-8")
    (tmp_path / "big.py").write_text("x = 1\n" * 200, encoding="utf-8")

    inv = inventory_repository(tmp_path, max_file_bytes=200)

    paths = {f.relative_path for f in inv.files}
    assert "src/app.py" in paths
    assert "src/index.ts" in paths
    assert "src/lib.go" in paths
    assert "README.md" in paths
    assert "pyproject.toml" in paths
    assert "tests/test_app.py" in paths

    assert "node_modules/pkg.js" not in paths
    assert "logo.png" not in paths
    assert "data.bin" not in paths
    assert "bundle.min.js" not in paths
    assert "big.py" not in paths

    tiers = {f.relative_path: f.coverage_tier for f in inv.files}
    assert tiers["src/app.py"] == CoverageTier.DEEP
    assert tiers["src/lib.go"] == CoverageTier.PARTIAL
    assert tiers["README.md"] == CoverageTier.INVENTORY_ONLY

    assert "pyproject.toml" in inv.manifests
    assert "tests/test_app.py" in inv.test_files

    reasons = {s.relative_path: s.reason for s in inv.skipped}
    assert reasons["node_modules"] == "excluded_directory"
    assert reasons["logo.png"] == "binary_file"
    assert reasons["data.bin"] == "binary_file"
    assert reasons["bundle.min.js"] == "generated_or_lockfile"
    assert reasons["big.py"] == "oversized_file"


def test_inventory_enforces_max_file_count_and_total_bytes(tmp_path: Path):
    for idx in range(5):
        (tmp_path / f"f{idx}.py").write_text("x = 1\n", encoding="utf-8")

    inv_count = inventory_repository(tmp_path, max_file_count=2)
    assert len(inv_count.files) == 2
    assert any(s.reason == "max_file_count_reached" for s in inv_count.skipped)

    inv_bytes = inventory_repository(tmp_path, max_total_source_bytes=12)
    assert inv_bytes.total_source_bytes <= 12
    assert any(s.reason == "max_total_source_bytes_reached" for s in inv_bytes.skipped)
