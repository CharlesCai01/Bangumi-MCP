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
uv run --locked --no-dev --python 3.12 bangumi-mcp
```

`--locked` makes uv fail instead of silently changing `uv.lock`.
`--no-dev` leaves test-only packages out of the server runtime.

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
