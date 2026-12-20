# MindPort

**Switch your AI. Keep your context.**

Your project's memory belongs to you, not your AI. MindPort builds a local index of a Git working tree and combines it with engineering decisions and tasks you explicitly record. A task query returns a small, evidence-linked brief you can hand to another coding agent without bringing along a conversation transcript.

## Try it

Requires Python 3.11+ and Git. Install from this checkout with `python -m pip install .`, then run these commands in an existing Git project.

```sh
mindport doctor
mindport init
mindport scan
mindport status
mindport note --kind decision --file auth/cache.py "Serialize token refresh per account"
mindport note --kind task "Fix authentication failing after token refresh"
mindport context "Fix authentication failing after token refresh" --budget 4096
mindport handoff "Fix authentication failing after token refresh"
mindport handoff "Fix authentication failing after token refresh" --format json --output handoff.json
```

Use `mindport --repo PATH …` to select another working directory. Commands support `--json`. Handoff prints a preview unless you supply `--output`, which creates a new file and refuses overwrite. Keep export files outside your checkout if you want them excluded from later scans. `--include-source` explicitly enables bounded excerpts from matching files with unchanged fingerprints.

## What the first version covers

- Git-visible tracked and non-ignored untracked files, with paths, sizes, fingerprints, language tags, and bounded coverage.
- Python definitions and imports with file and line references. Local import edges are static candidates. Other languages get file-level coverage.
- Markdown headings and selected `pyproject.toml` fields.
- A SQLite snapshot with freshness checks and separate decisions, tasks, problems, constraints, and observations.
- Deterministic lexical retrieval and versioned JSON or Markdown exports with exact UTF-8 byte limits.

The CLI works offline. It skips common secret paths, sensitive markers, links, binary data, non-UTF-8 content, and files above configured internal scan bounds. Sensitive data can still appear in ordinary paths, source, metadata, or notes. Inspect exports before sharing. Working-tree counts cover eligible raw file contents, and freshness is scoped to the scan policy. Stale indexed facts are withheld from exports until you scan again.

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
