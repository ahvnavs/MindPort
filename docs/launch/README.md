# MindPort Launch Kit

Honest, technically accurate drafts for review before publishing. Nothing in
this folder is automatically posted to external platforms.

## One-sentence description

MindPort is a local-first, dependency-free CLI and optional read-only MCP server
that preserves repository intelligence, tasks, decisions, and checkpoints so
you can switch AI coding assistants without losing context.

## GitHub repository description

Switch your AI. Keep your context. Local-first engineering memory, repository
intelligence, and optional read-only MCP server (Python 3.11+ stdlib core).

## Suggested repository topics

`python`, `cli`, `developer-tools`, `mcp`, `model-context-protocol`,
`engineering-memory`, `local-first`, `sqlite`, `static-analysis`, `ai-agents`,
`coding-assistant`, `open-source`

## Resume-ready project description

**MindPort** (Python 3.11+, SQLite, MCP, GitHub Actions) — Built a local-first
CLI, 8-view terminal explorer, and optional read-only MCP stdio server that
persists repository maps, Python AST import graphs, tasks, decisions, and
freshness-checked checkpoints across AI coding sessions. Zero mandatory runtime
dependencies; verified across Linux, Windows, and macOS Intel (core) and Linux/
Windows (MCP extra) on Python 3.11 and 3.14.

## Product announcement draft

MindPort v0.1.0 is live.

When an AI coding session ends, you shouldn't have to re-explain your repo or
lose track of decisions and verification status. MindPort keeps a local SQLite
map of your Git repository, Python AST definitions and static import edges,
active tasks, decisions, and append-only checkpoints—outside your working tree.

- Zero mandatory dependencies for the core CLI (Python 3.11+ stdlib)
- Byte-budgeted Markdown/JSON handoffs (`mindport handoff`) and `resume`
- 8-view offline terminal explorer (`mindport ui`)
- Optional read-only MCP stdio server (`mindport[mcp]`) exposing 11 tools

Website & interactive demo: https://ahvnavs.github.io/MindPort/
Source & release: https://github.com/ahvnavs/MindPort

## Hacker News — Show HN draft

**Title:** Show HN: MindPort – Local engineering memory and read-only MCP server for switching AI coding assistants

I built MindPort because switching between coding agents (or starting a fresh
session) keeps throwing away task context, decisions, and what was actually
verified.

MindPort stores project memory locally in SQLite outside your Git checkout:
- Git scanner with Python AST definitions & static import edges (freshness-checked)
- Tasks, decisions, append-only checkpoints, and attributed verification records
- Exact UTF-8 byte-budgeted Markdown/JSON handoffs and transactional imports
- 8-view offline terminal explorer (`mindport ui`)
- Optional read-only MCP stdio server (`mindport[mcp]`) with 11 tools bound to one project root

The core CLI has zero third-party runtime dependencies (Python 3.11+ stdlib).
It does not read private conversation histories or make network calls.

Limitations worth noting up front: static analysis is Python AST only (other
languages get file-level coverage), secret screening is best-effort, and MCP
transport being local doesn't stop a consuming assistant from sending returned
context to its provider. Also, `mindport[mcp]` is verified on Linux/Windows x64
(and historical macOS ARM64 runs), while macOS Intel is currently blocked by
upstream `cryptography` wheels pulled by the MCP SDK.

Interactive browser demo & docs: https://ahvnavs.github.io/MindPort/
Repo: https://github.com/ahvnavs/MindPort

## LinkedIn draft

Released MindPort v0.1.0 — an open-source, local-first CLI and optional
read-only MCP server for keeping engineering context when you switch AI coding
assistants.

It combines a freshness-checked SQLite index (Git files + Python AST static
imports), task/decision/checkpoint memory, byte-budgeted handoffs, an 8-view
terminal UI, and 11 project-bound read-only MCP tools—all with a
zero-dependency Python 3.11+ stdlib core.

Interactive demo: https://ahvnavs.github.io/MindPort/
GitHub: https://github.com/ahvnavs/MindPort

## Demo script (2 minutes)

1. Run `mindport init && mindport scan && mindport map` in a sample repo.
2. Run `mindport search "session"` and `mindport impact service/auth.py`.
3. Launch `mindport ui`, navigate with arrow keys, press `/` to search.
4. Start a task (`mindport task start`), record a decision and checkpoint.
5. Run `mindport resume` and `mindport handoff --format json --output handoff.json`.
6. Show `mindport connect codex` printing a reviewable MCP snippet.

## Suggested screenshots

- `docs/development/screenshots/home.png`
- `docs/development/screenshots/relationships.png`
- `docs/development/screenshots/search.png`
- `docs/development/screenshots/timeline.png`
- `docs/development/repository-audit-screenshots/light.png`
