# Changelog

All notable changes to MindPort are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-22

First public release of MindPort (`mindport==0.1.0`).

### Added

- Offline Git repository scanner with freshness checks, SQLite storage (schema 3),
  and deterministic lexical retrieval.
- Python AST definitions and static import-edge extraction, Markdown headings,
  and selected `pyproject.toml` metadata coverage.
- Provenance-aware repository maps, unified search, dependency traces, and
  potential change-impact analysis.
- Engineering memory: separate decisions, tasks, problems, constraints,
  observations, append-only progress checkpoints, and attributed verification
  records.
- Task lifecycle management, `resume`, and version 2 portable Markdown and JSON
  handoffs with exact UTF-8 byte budgets and transactional, explicitly
  authorized imports.
- Offline eight-view interactive terminal explorer (`mindport ui`) with keyboard
  navigation, three themes, plain dashboard snapshots, task context inspection,
  and explicit export.
- Optional local read-only MCP stdio server (`mindport[mcp]`, `mcp>=2.4,<3`)
  exposing 11 bounded project-intelligence tools: `project_status`,
  `repository_map`, `search`, `dependencies`, `dependents`, `impact`,
  `task_list`, `task_details`, `resume`, `context`, and `handoff_preview`.
- Reviewable AI-assistant configuration snippet generator (`mindport connect`)
  for Codex, Claude Code, Gemini CLI, and Google Antigravity.
- GitHub Actions release workflow, GitHub Pages product website, interactive
  browser demonstration, technical case study, and launch kit.

### Platform Support

- **Core CLI (standard-library-only):** verified on Linux x86_64, Windows
  x86_64, and macOS Intel with Python 3.11 and 3.14.
- **Optional MCP extra (`mindport[mcp]`):** verified on Linux x86_64 and Windows
  x86_64 with Python 3.11 and 3.14. Earlier macOS ARM64 runs passed; macOS
  Intel is currently unsupported for `mindport[mcp]` due to upstream
  `cryptography` wheel availability.
