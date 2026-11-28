"""Tests for Phase 1 GitHub URL validation, metadata resolution, snapshot checkout, and cleanup."""
from __future__ import annotations

from pathlib import Path
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from app.services.github.github_provider import (
    GitHubProviderError,
    GitHubRepositoryProvider,
    PrivateOrNotFoundRepoError,
    RepoTooLargeError,
    SnapshotTimeoutError,
)
from app.services.github.url_validator import InvalidGitHubURLError, validate_github_url


class TestURLValidator:
    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://github.com/octocat/Hello-World", ("octocat", "Hello-World")),
            ("https://github.com/octocat/Hello-World.git", ("octocat", "Hello-World")),
            ("https://github.com/octocat/Hello-World/", ("octocat", "Hello-World")),
            ("https://GITHUB.COM/my-org/my_repo.v2", ("my-org", "my_repo.v2")),
        ],
    )
    def test_valid_public_github_urls(self, url: str, expected: tuple[str, str]):
        assert validate_github_url(url) == expected

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "http://github.com/octocat/Hello-World",
            "git@github.com:octocat/Hello-World.git",
            "file:///etc/passwd",
            "https://gitlab.com/octocat/Hello-World",
            "https://127.0.0.1/octocat/Hello-World",
            "https://169.254.169.254/latest/meta-data",
            "https://localhost/octocat/Hello-World",
            "https://user:pass@github.com/octocat/Hello-World",
            "https://github.com:8443/octocat/Hello-World",
            "https://github.com/octocat/Hello-World?token=abc",
            "https://github.com/octocat/Hello-World#readme",
            "https://github.com/octocat/Hello-World/tree/main",
            "https://github.com/octocat/..",
            "https://github.com/../etc",
        ],
    )
    def test_rejects_unsafe_or_invalid_urls(self, bad_url: str):
        with pytest.raises(InvalidGitHubURLError):
            validate_github_url(bad_url)


class TestGitHubProvider:
    @pytest.mark.asyncio
    async def test_resolve_metadata_success(self, tmp_path: Path):
        import httpx

        sha = "a" * 40

        def _handler(request: httpx.Request) -> httpx.Response:
            if "/commits/" in str(request.url):
                return httpx.Response(200, text=sha)
            return httpx.Response(
                200,
                json={"private": False, "size": 500, "default_branch": "main"},
            )

        orig_client = httpx.AsyncClient

        def _client_factory(**kwargs):
            return orig_client(transport=httpx.MockTransport(_handler), **kwargs)

        provider = GitHubRepositoryProvider(temp_root=tmp_path)
        with patch("app.services.github.github_provider.httpx.AsyncClient", side_effect=_client_factory):
            meta = await provider.resolve_metadata("octocat", "Hello-World")

        assert meta.owner == "octocat"
        assert meta.repo == "Hello-World"
        assert meta.default_branch == "main"
        assert meta.commit_sha == sha

    @pytest.mark.asyncio
    async def test_resolve_metadata_rejects_private_redirect_and_oversized(self, tmp_path: Path):
        import httpx

        provider = GitHubRepositoryProvider(temp_root=tmp_path)
        orig_client = httpx.AsyncClient

        for status_code, payload, exc_type in [
            (302, {}, GitHubProviderError),
            (404, {}, PrivateOrNotFoundRepoError),
            (200, {"private": True, "size": 10}, PrivateOrNotFoundRepoError),
            (200, {"private": False, "size": 999_999_999}, RepoTooLargeError),
        ]:
            def _handler(_request: httpx.Request, sc=status_code, p=payload) -> httpx.Response:
                return httpx.Response(sc, json=p)

            def _client_factory(h=_handler, **kwargs):
                return orig_client(transport=httpx.MockTransport(h), **kwargs)

            with patch("app.services.github.github_provider.httpx.AsyncClient", side_effect=_client_factory):
                with pytest.raises(exc_type):
                    await provider.resolve_metadata("octocat", "Secret")

    @pytest.mark.asyncio
    async def test_acquire_snapshot_uses_safe_git_flags_and_cleanup_on_timeout(self, tmp_path: Path):
        sha = "b" * 40
        provider = GitHubRepositoryProvider(temp_root=tmp_path, git_timeout_seconds=5)

        seen_cmds: list[list[str]] = []

        def _fake_run(cmd, cwd=None, capture_output=True, text=True, timeout=5, shell=False):
            assert shell is False
            seen_cmds.append(cmd)
            return MagicMock(returncode=0, stdout="", stderr="")

        with patch("app.services.github.github_provider.subprocess.run", side_effect=_fake_run):
            workspace = await provider.acquire_snapshot("octocat", "Hello-World", sha, review_id="rev-1")

        assert workspace.exists()
        assert any("fetch" in cmd and sha in cmd for cmd in seen_cmds)
        assert all("protocol.file.allow=never" in cmd for cmd in seen_cmds)
        assert all("submodule.recurse=false" in cmd for cmd in seen_cmds)

        provider.cleanup_snapshot(workspace)
        assert not workspace.exists()

        # Timeout must raise SnapshotTimeoutError and clean up workspace
        def _timeout_run(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)

        with patch("app.services.github.github_provider.subprocess.run", side_effect=_timeout_run):
            with pytest.raises(SnapshotTimeoutError):
                await provider.acquire_snapshot("octocat", "Hello-World", sha, review_id="rev-timeout")
        assert not (tmp_path / "rev-timeout").exists()

    def test_cleanup_refuses_outside_temp_root(self, tmp_path: Path):
        temp_root = tmp_path / "repos"
        temp_root.mkdir()
        outside = tmp_path / "important"
        outside.mkdir()

        provider = GitHubRepositoryProvider(temp_root=temp_root)
        provider.cleanup_snapshot(outside)
        assert outside.exists()
