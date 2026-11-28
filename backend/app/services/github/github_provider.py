"""Public GitHub metadata resolution and safe pinned snapshot acquisition."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import uuid

import httpx

from app.core.config import settings
from app.core.interfaces import RepoMetadata
from app.core.logging import get_logger
from app.services.github.url_validator import validate_github_url

logger = get_logger(__name__)

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class GitHubProviderError(Exception):
    """Base error for GitHub metadata or checkout failures."""


class PrivateOrNotFoundRepoError(GitHubProviderError):
    """Raised when a repository is private, missing, or inaccessible."""


class RepoTooLargeError(GitHubProviderError):
    """Raised when repository size exceeds MAX_REPOSITORY_BYTES."""


class SnapshotTimeoutError(GitHubProviderError):
    """Raised when git fetch/checkout exceeds timeout."""


def _handle_remove_readonly(func, path, _exc_info) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


class GitHubRepositoryProvider:
    """RepositoryProvider implementation for public GitHub repositories."""

    def __init__(
        self,
        *,
        temp_root: Path | None = None,
        git_timeout_seconds: int = 120,
    ) -> None:
        self._temp_root = (temp_root or Path(settings.temp_repository_root)).resolve()
        self._git_timeout = git_timeout_seconds

    def validate_url(self, repository_url: str) -> tuple[str, str]:
        return validate_github_url(repository_url)

    async def resolve_metadata(self, owner: str, repo: str) -> RepoMetadata:
        """Resolve public repo metadata and immutable commit SHA via GitHub REST API."""
        repo_api = f"https://api.github.com/repos/{owner}/{repo}"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "CodeSentinel/0.2",
        }

        async with httpx.AsyncClient(follow_redirects=False, timeout=15.0) as client:
            resp = await client.get(repo_api, headers=headers)
            if resp.status_code in (301, 302, 303, 307, 308):
                raise GitHubProviderError("Unsafe redirect rejected during metadata lookup.")
            if resp.status_code in (401, 403, 404):
                raise PrivateOrNotFoundRepoError(
                    f"Repository '{owner}/{repo}' is private or not found."
                )
            if resp.status_code != 200:
                raise GitHubProviderError(
                    f"GitHub API metadata lookup failed (HTTP {resp.status_code})."
                )

            data = resp.json()
            if data.get("private") is True:
                raise PrivateOrNotFoundRepoError(
                    f"Repository '{owner}/{repo}' is private."
                )

            size_kb = int(data.get("size") or 0)
            if size_kb * 1024 > settings.max_repository_bytes:
                raise RepoTooLargeError(
                    f"Repository size ({size_kb} KiB) exceeds MAX_REPOSITORY_BYTES."
                )

            default_branch = str(data.get("default_branch") or "main")

            commit_api = f"https://api.github.com/repos/{owner}/{repo}/commits/{default_branch}"
            commit_resp = await client.get(
                commit_api,
                headers={**headers, "Accept": "application/vnd.github.sha"},
            )
            if commit_resp.status_code != 200:
                raise GitHubProviderError(
                    f"Failed to resolve commit SHA for branch '{default_branch}'."
                )
            commit_sha = commit_resp.text.strip().lower()
            if not _SHA_RE.match(commit_sha):
                raise GitHubProviderError("Resolved commit SHA is not a valid 40-char hex SHA.")

        return RepoMetadata(
            owner=owner,
            repo=repo,
            default_branch=default_branch,
            commit_sha=commit_sha,
            size_kb=size_kb,
        )

    async def acquire_snapshot(
        self,
        owner: str,
        repo: str,
        commit_sha: str,
        review_id: str | None = None,
    ) -> Path:
        """Checkout pinned *commit_sha* into an isolated workspace without executing hooks."""
        if not _SHA_RE.match(commit_sha):
            raise GitHubProviderError("Invalid commit SHA for snapshot acquisition.")

        self._temp_root.mkdir(parents=True, exist_ok=True)
        workspace = (self._temp_root / (review_id or str(uuid.uuid4()))).resolve()
        if not workspace.is_relative_to(self._temp_root):
            raise GitHubProviderError("Invalid workspace path.")
        workspace.mkdir(parents=True, exist_ok=True)

        remote_url = f"https://github.com/{owner}/{repo}.git"
        try:
            await asyncio.to_thread(
                self._run_git_checkout,
                workspace,
                remote_url,
                commit_sha,
            )
        except Exception:
            self.cleanup_snapshot(workspace)
            raise

        return workspace

    def _run_git_checkout(self, workspace: Path, remote_url: str, commit_sha: str) -> None:
        base_flags = [
            "git",
            "-c",
            f"core.hooksPath={os.devnull}",
            "-c",
            "protocol.file.allow=never",
            "-c",
            "submodule.recurse=false",
        ]
        commands = [
            [*base_flags, "init"],
            [*base_flags, "remote", "add", "origin", remote_url],
            [*base_flags, "fetch", "--depth", "1", "origin", commit_sha],
            [*base_flags, "checkout", "--detach", "FETCH_HEAD"],
        ]
        for cmd in commands:
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(workspace),
                    capture_output=True,
                    text=True,
                    timeout=self._git_timeout,
                    shell=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise SnapshotTimeoutError(
                    f"Git operation timed out after {self._git_timeout}s."
                ) from exc
            if proc.returncode != 0:
                raise GitHubProviderError(
                    f"Git snapshot command failed: {(proc.stderr or proc.stdout).strip()[:200]}"
                )

    def cleanup_snapshot(self, workspace_path: Path) -> None:
        """Safely delete *workspace_path* if it resides under temp_repository_root."""
        resolved = workspace_path.resolve()
        if resolved == self._temp_root or not resolved.is_relative_to(self._temp_root):
            logger.warning("Refusing to clean path outside temp_repository_root", path=str(resolved))
            return
        if resolved.exists():
            shutil.rmtree(resolved, onerror=_handle_remove_readonly)
