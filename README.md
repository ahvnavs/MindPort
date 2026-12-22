# MindPort

**Switch your AI. Keep your context.**

When you join an unfamiliar Git project, MindPort gives you a map of where to
start reading. Search for an authentication symbol, follow the files that import
it, and see which decisions and tests are connected to a proposed change.
Record checkpoints as you work so the next session or coding assistant can pick
up with the same task, progress, and evidence.

## Try it

Requires Python 3.11+ and Git. Install from this checkout with `python -m pip install .`, then run these commands in an existing Git project.

```sh
mindport doctor
mindport init
mindport scan
mindport map
mindport search "authentication"
mindport dependencies service/auth.py
mindport impact service/auth.py
mindport ui
```

Replace `service/auth.py` with a path from your map. In the explorer, press
`/` to search, use the arrow keys to move, and press Enter to open a result.
Press `?` for help or `q` to quit. For a self-contained walkthrough, run
`python examples/exploration_demo.py --interactive`.
[Repository exploration tutorial](docs/exploration-tutorial.md) ·
[Terminal screenshots](docs/development/milestone-005.md#terminal-captures)

Use `mindport --repo PATH …` to select another working directory. Commands support `--json`. Handoff prints a preview unless you supply `--output`, which publishes a complete artifact at a new path and refuses overwrite. Keep export files outside your checkout if you want them excluded from later scans. `--include-source` explicitly enables bounded excerpts from matching files with unchanged fingerprints.

## What MindPort indexes

- Git-visible tracked and non-ignored untracked files, with paths, sizes, fingerprints, language tags, and bounded coverage.
- Python definitions and imports with file and line references. Local import edges are static candidates. Other languages get file-level coverage.
- Markdown headings and selected `pyproject.toml` fields.
- A SQLite snapshot with freshness checks and separate decisions, tasks, problems, constraints, and observations.
- Deterministic lexical retrieval and versioned JSON or Markdown exports with exact UTF-8 byte limits.

The CLI works offline. It skips common secret paths, sensitive markers, links, binary data, non-UTF-8 content, and files above configured internal scan bounds. Sensitive data can still appear in ordinary paths, source, metadata, or notes. Inspect exports before sharing. Working-tree counts cover eligible raw file contents, and freshness is scoped to the scan policy. Stale indexed facts are withheld until you scan again, including after an update to the analysis contract.

By default, the database lives under `$XDG_STATE_HOME/mindport` or `~/.local/state/mindport`. Set `MINDPORT_HOME` to use another private canonical directory outside the checkout. Repository moves and separate clones get separate path-keyed stores.

Read the [architecture](docs/architecture.md), [storage and provenance contract](docs/contracts.md), [threat model](docs/threat-model.md), [competitive landscape](docs/competitive-landscape.md), and [milestone report](docs/milestone-001.md).

See the [independent foundation audit](docs/development/foundation-audit.md) for verification evidence.

## Continue work in a new session

```sh
mindport task start "Handle session expiry" --goal "Reject expired sessions"
mindport task decision "Enforce expiry before routing"
mindport checkpoint --summary "Added validation" --unfinished "Test the expiry boundary"
mindport resume
mindport handoff --format json --out task-handoff.json
```

Resume brings together the selected task, recent progress, reported verification,
and current local repository intelligence. Version 2 task handoffs can be
inspected and explicitly imported into another checkout. MindPort stores
project knowledge without reading private conversation history or restoring a
coding assistant's internal state. [Continuation tutorial](docs/continuation-tutorial.md) ·
[CLI reference](docs/cli.md)

## Connect coding assistants

Install the optional MCP capability with `python -m pip install 'mindport[mcp]'`,
then print a setup snippet with `mindport connect codex` (also supports Claude
Code, Gemini CLI, and Google Antigravity). Review and merge the snippet yourself;
MindPort does not edit agent settings. The local stdio server is read-only and
bound to one Git project. Each client sees the same persistent tasks, decisions,
checkpoints, source map, and bounded context without relying on an earlier chat.
The core CLI remains standard-library-only. See the
[MCP integration guide](docs/mcp-integration.md) for schemas, privacy details,
verified vendor formats, supported optional-package platforms, and the
multi-session tutorial. The MCP extra currently supports Linux and Windows
x64 plus macOS ARM64; the standard-library core remains tested on macOS Intel.
