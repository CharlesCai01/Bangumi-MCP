"""Regression tests for security-sensitive boundaries."""

from __future__ import annotations

import json
import sys
from urllib.parse import quote

import httpx
import pytest
from mcp import Client

from bangumi_mcp.__main__ import main
from bangumi_mcp.bangumi_client import BangumiClient, MAX_RETRY_DELAY, _retry_delay
from bangumi_mcp.validation import encode_username_path, validate_base_url
from conftest import make_server


def _client(
    handler,
    *,
    retries: int = 2,
) -> BangumiClient:
    return BangumiClient(
        token="test-token",
        transport=httpx.MockTransport(handler),
        retries=retries,
    )


@pytest.mark.anyio
async def test_transport_error_does_not_retry_mutating_request() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        raise httpx.ReadTimeout("simulated timeout after send", request=request)

    client = _client(handler)
    try:
        status, payload = await client.post_index()
    finally:
        await client.close()

    assert status == 0
    assert len(calls) == 1
    assert "may have reached" in payload["description"]


@pytest.mark.anyio
async def test_rate_limit_does_not_retry_mutating_request() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "0"}, request=request)

    client = _client(handler)
    try:
        status, _ = await client.post_index()
    finally:
        await client.close()

    assert status == 429
    assert calls == 1


@pytest.mark.anyio
async def test_safe_method_still_retries_transport_error() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("first attempt timed out", request=request)
        return httpx.Response(200, json=[{"weekday": {"id": 1}, "items": []}], request=request)

    client = _client(handler)
    try:
        status, payload = await client.get_calendar()
    finally:
        await client.close()

    assert status == 200
    assert len(payload) == 1
    assert calls == 2


def test_retry_after_is_bounded_and_non_finite_values_are_ignored() -> None:
    response = httpx.Response(429, headers={"Retry-After": "1e300"})
    assert _retry_delay(response, 0) == MAX_RETRY_DELAY

    response = httpx.Response(429, headers={"Retry-After": "inf"})
    assert _retry_delay(response, 0) == 0.25

    response = httpx.Response(429, headers={"Retry-After": "not-a-number"})
    assert _retry_delay(response, 0) == 0.25


@pytest.mark.parametrize(
    "username",
    ["", ".", "..", "../me", "a/b", "a\\b", "a?b", "a#b", "a%2fb", "line\nbreak"],
)
def test_username_rejects_path_and_control_syntax(username: str) -> None:
    with pytest.raises(ValueError):
        encode_username_path(username)


@pytest.mark.anyio
async def test_username_is_encoded_as_one_path_segment() -> None:
    username = "名字 空格+1"
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.raw_path.decode("ascii").split("?")[0]
        return httpx.Response(200, json={"id": 1, "username": username})

    client = _client(handler, retries=0)
    try:
        status, _ = await client.get_user_info(username)
    finally:
        await client.close()

    assert status == 200
    assert seen["path"] == "/v0/users/" + quote(username, safe="")


def test_base_url_allows_only_official_https_or_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    assert validate_base_url("https://api.bgm.tv/") == "https://api.bgm.tv"
    assert validate_base_url("http://127.0.0.1:18080") == "http://127.0.0.1:18080"

    for value in (
        "http://api.bgm.tv",
        "https://evil.example",
        "https://user:pass@api.bgm.tv",
        "https://api.bgm.tv/path?x=1",
        "file:///etc/passwd",
    ):
        with pytest.raises(ValueError):
            validate_base_url(value)

    monkeypatch.setenv("BANGUMI_ALLOW_CUSTOM_API_BASE", "1")
    assert validate_base_url("https://trusted-proxy.example/api") == "https://trusted-proxy.example/api"


@pytest.mark.anyio
async def test_private_user_fields_are_not_returned_by_user_tool() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v0/me"
        return httpx.Response(
            200,
            json={
                "id": 1,
                "username": "me",
                "nickname": "Me",
                "email": "private@example.com",
                "reg_time": "2026-01-01T00:00:00+08:00",
                "time_offset": 8,
            },
        )

    client, mcp = make_server(handler)
    try:
        async with Client(mcp) as c:
            result = await c.call_tool("bangumi_get_user", {})
            assert result.is_error is False
            serialized = json.dumps(result.structured_content)
            assert "private@example.com" not in serialized
            assert '"email"' not in serialized
            assert '"username": "me"' in serialized
    finally:
        await client.close()


@pytest.mark.anyio
async def test_write_tools_do_not_claim_idempotence() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("list_tools must not call the API")

    client, mcp = make_server(handler)
    try:
        async with Client(mcp) as c:
            tools = {tool.name: tool for tool in (await c.list_tools()).tools}
            assert tools["bangumi_manage_index"].annotations.idempotent_hint is False
            assert tools["bangumi_update_collection"].annotations.idempotent_hint is False
    finally:
        await client.close()


def test_http_transport_requires_explicit_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["bangumi-mcp", "--mode", "sse"])
    monkeypatch.delenv("BANGUMI_MCP_ALLOW_UNAUTHENTICATED_HTTP", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        main()
    assert excinfo.value.code == 2
