# Locked runtime for this fork

This fork runs the Bangumi MCP server with a pinned source snapshot and locked
dependencies.

- Source baseline: upstream `etherwindy/Bangumi-MCP` commit
  `bb28be658b7e115bdce053efdd10b80fd76bbf6b`.
- Dependency lock: `uv.lock` (authoritative, includes artifact hashes).
- Runtime-only export: `requirements.runtime.lock.txt` (generated from
  `uv.lock` for review and independent installation; do not edit by hand).
- Python: 3.12 (the lockfile also carries resolutions for the other supported
  versions).

## Start

From the repository root:

```powershell
uv sync --locked --no-dev
uv run --locked --no-sync --no-dev --python 3.12 bangumi-mcp
```

`--locked` makes uv fail instead of silently changing `uv.lock`.
`--no-dev` leaves test-only packages out of the server runtime.
After the environment is built, `--no-sync` avoids rebuilding it on every
server launch. Re-run the sync command manually after a reviewed lock change.

The runtime export was generated with:

```powershell
uv export --locked --no-dev --no-emit-project --output-file requirements.runtime.lock.txt
```

## Update deliberately

Do not pull or merge upstream changes automatically. After reviewing and
accepting an upstream change:

```powershell
uv lock
uv sync --locked
uv run --locked --no-sync pytest -q
uv export --locked --no-dev --no-emit-project --output-file requirements.runtime.lock.txt
```

Review both lockfiles in the diff, commit them together with the source change,
and update the DSH MCP configuration to the new pinned commit.

## Security hardening in this fork

Applied after the 2026-12-19 audit:

- Refreshed the runtime lock (`anyio 4.16.0`, `certifi 2026.11.20`,
  `cryptography 51.0.1`, `opentelemetry-api 1.46.2`, `pyjwt 2.15.1`).
- Pinned the isolated build backend to `setuptools==84.2.1` rather than a
  floating `>=` range.
- Automatic retries are limited to safe methods; a transport error during a
  mutating request returns an "outcome may be unknown" error instead of
  replaying it. `Retry-After` is capped at 10 seconds.
- `BANGUMI_API_BASE_URL` accepts only `https://api.bgm.tv` or loopback hosts.
  Set `BANGUMI_ALLOW_CUSTOM_API_BASE=1` only for a trusted custom endpoint.
- The unauthenticated SSE/Streamable HTTP modes are disabled unless
  `BANGUMI_MCP_ALLOW_UNAUTHENTICATED_HTTP=1` is explicitly set. Prefer stdio.
- User profile results drop undeclared upstream fields (notably private
  `email`); usernames are validated as one URL path segment; resource reads
  are no longer advertised as publicly cacheable.
