# CLI reference

Use `mindport --repo PATH COMMAND` from outside the checkout. JSON-capable
commands accept `--json`. Run a command with `--help` for argument details.

| Command | Purpose |
| --- | --- |
| `doctor`, `init`, `scan`, `status` | Check prerequisites, initialize storage, rebuild and inspect the index |
| `note --kind KIND TEXT`, `notes` | Create and list project-level memory |
| `context QUERY` | Retrieve query-relevant repository intelligence and project notes |
| `task start TITLE --goal GOAL` | Capture a baseline and select a new active task |
| `task list`, `task show [--task ID]` | Inspect tasks and selection |
| `task update [--task ID]` | Update title, objective, description, acceptance criteria or references |
| `task select ID` | Select a task independently of lifecycle |
| `task activate`, `task pause`, `task complete`, `task abandon` | Change lifecycle and optionally name a task |
| `task decision TEXT [--file PATH]` | Append a task-specific decision |
| `checkpoint --summary TEXT` | Append a checkpoint and capture the current eligible repository observation |
| `history [--task ID]`, `show RECORD_ID` | Inspect full recorded task history or one immutable record |
| `evidence --command TEXT --outcome TEXT` | Record verification claims and optional provenance, checkpoint, exit code and excerpt |
| `resume [--task ID]` | Read the current task context |
| `handoff QUERY` | Generate the existing version 1 query-based handoff |
| `handoff [--task ID]` | Generate a version 2 task-continuity handoff |
| `inspect-pack PACK.json` | Validate portable task memory outside a repository |
| `import-pack PACK.json` | Compare scope, identity and conflicts with the local project |

`task start` accepts `--planned`, `--description`, repeatable `--criterion`, and
repeatable `--file`. `task update` replaces the criterion or file list when
either option is supplied. Use `--clear-criteria` or `--clear-files` to clear
that list. Selection remains explicit even when a task is paused or completed.
Activation selects the task. Selection has no effect on other task states.

Checkpoints and evidence accept `--input FILE` or `--input -` for bounded
UTF-8 JSON on standard input. CLI flags override corresponding JSON fields.
Checkpoint keys are `summary`, `decisions`, `completed`, `unfinished`,
`blockers`, and `next_action`. Evidence keys are `command`, `outcome`,
`exit_code`, `excerpt`, `checkpoint_id`, and `provenance`. Text fields are
claims and credentials should be removed before recording them.

Resume and handoff use Markdown by default. Use `--format json` or `--json`,
and use `--budget BYTES` to set an exact serialized byte ceiling. Handoff
previews on stdout unless `--out PATH` or `--output PATH` creates a new file.
Version 2 task output omits raw source. Version 1 query output retains
`--include-source`.

Import defaults to a dry run. Apply explicitly with `--apply`. Import from a
different local project ID additionally requires `--allow-other-project`.
New claims bearing the local project ID require `--allow-unverified-source`.
Review omitted history and unresolved checkpoint references in the preview.
Compact exports transfer selected memory. Use the local SQLite backup procedure
for complete storage recovery. Import leaves selection unchanged. Use `task select ID` after reviewing
imported records. The JSON artifacts contain escaped strings and are intended
for inspection before sharing with a downstream assistant.

Exit codes are 0 for success, 1 for operational or validation failure, 2 for
command syntax errors, and 130 for interrupts handled by the CLI.

## Explore the repository

| Command | Purpose | Options |
|---|---|---|
| `map` | Summarize indexed structure, languages, symbols and imports | `--path RELATIVE_PATH`, `--depth 1..12`, `--limit 1..200` |
| `search QUERY` | Find indexed paths, symbols, modules and recorded memory | `--type file\|symbol\|module\|note\|task\|decision\|checkpoint`, `--limit` |
| `dependencies REF` | Follow outgoing imports one hop | `--limit` |
| `dependents REF` | Follow incoming imports one hop | `--limit` |
| `trace REF` | Explore import paths across multiple hops | `--direction incoming\|outgoing`, `--depth`, `--limit` |
| `impact REF [REF ...]` | Find potentially affected files, tests and recorded associations | `--depth`, `--limit` |
| `ui` | Explore in a terminal or print the Home dashboard | `--snapshot`, `--theme dark\|light\|mono`, `--no-color` |

Each command accepts `--json` or `--format json`. References can be full indexed
paths, unique basenames, Python module names, symbols, or explicit result IDs.
Full paths take precedence. Ambiguity diagnostics list up to ten explicit
candidate IDs. Symbol and module inputs identify the containing file for import
operations. Trace defaults to outgoing and depth 3. Impact defaults to depth
8 and accepts up to 100 references. The result limit defaults to 30 per group.
Traversal returns each reached file once along a shortest path. Revisit counts
and cycle flags describe additional paths. Impact includes unresolved outgoing
candidates on visited files in a separate group. Map JSON includes
`relationship_nodes` for edge endpoints outside the displayed structure
and symbol lists.
Run `mindport scan` when freshness is stale or unscanned. Run `mindport init`
when opening older storage that requires migration. Upgrading the scan analysis
format requires a new `mindport scan`. Stored task records remain accessible.
Export destinations require an existing directory, without linked components,
on a filesystem that supports hard links. In the UI, review the destination
with Enter and press `y` to publish.

The UI emits an undecorated dashboard when redirected or when `CI` is set.
Use `ui --json` to consume the dashboard programmatically. The task, history,
show, resume and handoff commands expose the corresponding data without a TTY.
[Keyboard reference](keyboard-shortcuts.md) · [Analysis limitations](analysis-limitations.md)

## Agent integration

| Command | Use |
| --- | --- |
| `mindport mcp --project PATH` | Start the optional local read-only MCP stdio server bound to this Git project |
| `mindport connect [codex\|claude\|gemini\|antigravity]` | Print reviewable client setup or generic handoff instructions |

Install the server extra with `python -m pip install 'mindport[mcp]'`. Its
11 tools are documented in the [MCP integration guide](mcp-integration.md).
The optional extra is verified on Linux and Windows x64 and macOS ARM64. The
core CLI remains verified on macOS Intel; the SDK's mandatory cryptography
dependency currently has no Intel macOS wheel.
They use the same map, search, dependency, impact, task, context, and handoff
engines as the CLI. Tool results default to 24,000 serialized UTF-8 bytes and
accept a 512–64,000-byte `budget_bytes` parameter. `connect` never writes client
settings; merge its output manually. For clients without MCP, use the existing
`mindport handoff --format json` path.
