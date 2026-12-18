"""Shared validation helpers for untrusted tool input and API endpoints."""

from __future__ import annotations

import os
import re
from urllib.parse import quote, urlsplit

# Bangumi usernames are used as a single URL path segment. Keep the rule
# permissive enough for existing non-ASCII names while rejecting path syntax
# and control characters, then percent-encode the accepted value.
USERNAME_MAX_LENGTH = 64
# JSON Schema regex used by pydantic-core has no look-around support, so reject
# a leading dot (which also excludes "." and "..") without a look-ahead.
USERNAME_PATTERN = r"^[^./\\?#%\x00-\x1F\x7F][^/\\?#%\x00-\x1F\x7F]*$"
_USERNAME_RE = re.compile(USERNAME_PATTERN)

_OFFICIAL_API_HOST = "api.bgm.tv"
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def encode_username_path(username: str) -> str:
    """Validate a username and encode it as exactly one URL path segment."""
    if (
        not isinstance(username, str)
        or not username
        or len(username) > USERNAME_MAX_LENGTH
        or _USERNAME_RE.fullmatch(username) is None
    ):
        raise ValueError("Invalid Bangumi username")
    return quote(username, safe="")


def validate_base_url(raw_url: str) -> str:
    """Allow the official HTTPS API or loopback endpoints by default.

    ``BANGUMI_ALLOW_CUSTOM_API_BASE=1`` is an explicit escape hatch for trusted
    local proxies or test environments. The normal DSH deployment does not set
    it, so an inherited environment variable cannot silently redirect the
    bearer token to an arbitrary host.
    """
    candidate = (raw_url or "").strip().rstrip("/")
    parsed = urlsplit(candidate)
    host = (parsed.hostname or "").lower()

    if (
        parsed.scheme not in {"http", "https"}
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("BANGUMI_API_BASE_URL must be a plain HTTP(S) base URL")

    if os.getenv("BANGUMI_ALLOW_CUSTOM_API_BASE") == "1":
        return candidate
    if parsed.scheme == "https" and host == _OFFICIAL_API_HOST:
        return candidate
    if host in _LOOPBACK_HOSTS:
        return candidate
    raise ValueError(
        "BANGUMI_API_BASE_URL must use https://api.bgm.tv or a loopback host; "
        "set BANGUMI_ALLOW_CUSTOM_API_BASE=1 only for a trusted endpoint"
    )
