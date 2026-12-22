# MindPort — Technical Case Study

## The problem

AI coding assistants operate in ephemeral sessions. When a conversation hits a
context limit, switches tools, or ends for the day, developers lose:

- Which task was active and what decisions had already been made.
- Which files and dependencies were relevant to the change.
- Which test or verification results were actually observed versus merely
  assumed.

Relying on proprietary chat histories couples project memory to a single vendor
and mixes speculative conversation with repository facts.

## Design goals

1. **Zero mandatory dependencies** for the core CLI (Python 3.11+ standard
   library only).
2. **Strict provenance separation:** keep observed repository facts,
   user-authored decisions, attributed verification records, and imported
   historical claims distinct.
3. **Freshness over convenience:** withhold stale indexed facts when source
   fingerprints change rather than returning misleading context.
4. **Deterministic, bounded retrieval:** exact UTF-8 byte budgets for exports
   and MCP responses instead of opaque token heuristics.
5. **Local-first portability:** SQLite storage outside the working tree, plus
   versioned JSON/Markdown handoffs with transactional import validation.

## Architecture highlights

- **Scanner (`src/mindport/repository.py`):** discovers Git-visible files,
  skips common secret patterns/symlinks/binaries/oversized files, extracts
  Python AST definitions and static import edges, Markdown headings, and
  selected `pyproject.toml` fields.
- **Store (`src/mindport/store.py`):** path-keyed SQLite database (schema 3)
  storing snapshots, files, symbols, edges, tasks, decisions, problems,
  constraints, observations, and append-only checkpoints.
- **Exploration (`src/mindport/explore.py`):** provenance-aware repository
  map, unified lexical search, dependency traces, and potential change-impact
  analysis.
- **Continuity & packs (`src/mindport/continuity.py`, `src/mindport/packs.py`):**
  task lifecycle, `resume`, version 2 portable handoffs, and transactional
  import with explicit authorization checks.
- **Terminal explorer (`src/mindport/terminal.py`):** eight-view offline UI
  with keyboard navigation and three themes.
- **Optional MCP server (`src/mindport/mcp_server.py`):** uses the official
  MCP Python SDK v2 over stdio, binds strictly to one Git project root, and
  exposes 11 read-only tools with validated output bounds (default 24,000 UTF-8
  bytes, range 512–64,000).

## Key trade-offs

- **Static AST edges vs. runtime call graphs:** predictable, offline, and fast,
  at the cost of not modeling dynamic dispatch or non-Python call graphs.
- **UTF-8 byte budgets vs. token counts:** exact and model-independent, even
  though byte counts only approximate tokenizer lengths.
- **Stdlib core vs. optional MCP SDK:** preserves lightweight installation and
  offline operation while still supporting standard MCP clients where `mcp>=2.4`
  wheels are available.

## Security & privacy decisions

- Secret screening skips common sensitive filenames and markers, but is
  explicitly documented as best-effort.
- No MCP tool accepts arbitrary file paths or a `project` override, and no tool
  can write files, mutate tasks, run shell commands, or open network sockets.
- `mindport connect` prints reviewable configuration snippets without modifying
  personal agent configuration files.
- Returned repository text is treated as untrusted data; local MCP transport
  does not prevent a consuming assistant from transmitting context to its
  provider.

## Verification & platform status

- Core CLI verified on Linux x86_64, Windows x86_64, and macOS Intel with
  Python 3.11 and 3.14 (CI run `51137176572`).
- Optional `mindport[mcp]` verified on Linux x86_64 and Windows x86_64 with
  Python 3.11 and 3.14. Earlier macOS ARM64 runs passed (`51119835625`,
  `51124432667`).
- macOS Intel is currently unsupported for `mindport[mcp]` due to upstream
  `cryptography` wheel availability (`pyjwt[crypto]` transitive dependency).

## Known limitations

- No native AI-client session (Codex/Claude/Gemini/Antigravity) has been
  independently executed; integration is verified at the MCP protocol level
  and against official configuration documentation.
- Non-Python languages receive file-level coverage only.
- MindPort is not an operating-system sandbox.
