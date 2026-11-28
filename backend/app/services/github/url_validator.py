"""Strict public GitHub repository URL validator.

Rejects:
- Non-HTTPS schemes (http, ssh, git, file, javascript, etc.)
- Non-github.com hosts, IP literals, localhost, subdomains
- Embedded credentials (user:pass@github.com)
- Explicit ports, query strings, fragments
- Path traversal ('..') or extra path segments beyond /owner/repo
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


class InvalidGitHubURLError(ValueError):
    """Raised when a submitted repository URL fails public GitHub validation."""


def validate_github_url(repository_url: str) -> tuple[str, str]:
    """Validate and canonicalize a public GitHub URL into (owner, repo)."""
    raw = (repository_url or "").strip()
    if not raw:
        raise InvalidGitHubURLError("Repository URL must not be empty.")

    parsed = urlparse(raw)

    if parsed.scheme.lower() != "https":
        raise InvalidGitHubURLError("Only HTTPS public GitHub URLs are supported.")

    if parsed.username is not None or parsed.password is not None:
        raise InvalidGitHubURLError("Credentials in repository URL are not allowed.")

    if parsed.port is not None:
        raise InvalidGitHubURLError("Custom ports in repository URL are not allowed.")

    if (parsed.hostname or "").lower() != "github.com":
        raise InvalidGitHubURLError("Only github.com repositories are supported.")

    if parsed.query or parsed.fragment:
        raise InvalidGitHubURLError("Query parameters and fragments are not allowed.")

    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) != 2:
        raise InvalidGitHubURLError(
            "Repository URL must have the form https://github.com/<owner>/<repo>."
        )

    owner, repo = parts
    if repo.endswith(".git"):
        repo = repo[:-4]

    if ".." in owner or ".." in repo:
        raise InvalidGitHubURLError("Path traversal segments are not allowed.")

    if not _OWNER_RE.match(owner) or not _REPO_RE.match(repo) or repo in {".", ".."}:
        raise InvalidGitHubURLError("Invalid GitHub owner or repository name.")

    return owner, repo
