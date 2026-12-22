# MindPort

**Switch your AI. Keep your context.**

*Your project's memory belongs to you, not your AI.*

When an AI coding session ends, developers often lose important project context, repeat repository analysis, and spend time explaining earlier decisions. MindPort preserves useful project knowledge locally in a SQLite store and helps the next session—or a different coding assistant—continue where you left off.

**Current release:** `v0.1.0` · **License:** MIT · **Core runtime:** Python 3.11+ standard library only · **Website:** [ahvnavs.github.io/MindPort](https://ahvnavs.github.io/MindPort/)

![MindPort terminal explorer showing repository intelligence and task context](docs/development/screenshots/home.png)

## Why MindPort?

- **Local-first engineering memory:** Store tasks, goals, decisions, constraints, problems, observations, and append-only checkpoints outside your Git working tree.
- **Deterministic repository intelligence:** Map Git-visible files, Python AST definitions, static import edges, Markdown headings, and selected `pyproject.toml` fields with explicit freshness checks.
- **Agent-independent continuity:** Generate byte-budgeted Markdown or JSON handoffs (`mindport handoff`) and resume packets (`mindport resume`) without reading private conversation histories.
- **Optional read-only MCP server:** Expose 11 bounded, project-scoped tools over local stdio to compatible assistants (`mindport[mcp]`).
- **Zero mandatory dependencies:** The core CLI uses only the Python standard library and works offline.

## Installation

Requires Python **3.11+** and **Git**.

### From GitHub Releases (recommended)

Download the `mindport-0.1.0-py3-none-any.whl` and `SHA256SUMS.txt` from the [v0.1.0 GitHub Release](https://github.com/ahvnavs/MindPort/releases/tag/v0.1.0), verify the checksum, and install in an isolated user-local environment:

```sh
# Linux / macOS
python3 -m venv ~/.local/share/mindport-venv
~/.local/share/mindport-venv/bin/pip install mindport-0.1.0-py3-none-any.whl
ln -s ~/.local/share/mindport-venv/bin/mindport ~/.local/bin/mindport
mindport --version
```

```powershell
# Windows (PowerShell)
python -m venv "$env:LOCALAPPDATA\MindPort\venv"
& "$env:LOCALAPPDATA\MindPort\venv\Scripts\pip.exe" install mindport-0.1.0-py3-none-any.whl
& "$env:LOCALAPPDATA\MindPort\venv\Scripts\mindport.exe" --version
```

Or with [`pipx`](https://pipx.pypa.io/):

```sh
pipx install ./mindport-0.1.0-py3-none-any.whl
```

### Optional MCP server

```sh
pip install 'mindport-0.1.0-py3-none-any.whl[mcp]'
```

### From a source checkout

```sh
python -m pip install .
# With optional MCP extra:
python -m pip install '.[mcp]'
```

### Upgrading & uninstalling

- **Upgrade:** Install the newer release wheel into the same virtual environment (or `pipx install --force`). MindPort preserves your local store.
- **Uninstall:** `pip uninstall mindport` (or `pipx uninstall mindport`). Uninstalling **never** deletes your local project memory.
- **Remove local project memory explicitly:** Delete the MindPort state directory (`$XDG_STATE_HOME/mindport`, `~/.local/state/mindport`, or your custom `MINDPORT_HOME`).

## Quick start

Run inside any existing Git repository:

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

Replace `service/auth.py` with a path from `mindport map`. In the interactive terminal explorer (`mindport ui`), press `/` to search, arrow keys to move, `Enter` to open a result, `?` for help, and `q` to quit.

## Task continuity & agent handoffs

```sh
mindport task start "Handle session expiry" --goal "Reject expired sessions"
mindport task decision "Enforce expiry before routing"
mindport checkpoint --summary "Added validation" --unfinished "Test the expiry boundary"
mindport resume
mindport handoff --format json --output task-handoff.json
```

`resume` combines the selected task, recent checkpoints, attributed verification records, and current local repository intelligence. Version 2 JSON handoffs can be inspected and explicitly imported into another checkout using transactional validation.

## Terminal explorer

| Home dashboard | Relationships | Timeline |
| --- | --- | --- |
| ![Home](docs/development/screenshots/home.png) | ![Relationships](docs/development/screenshots/relationships.png) | ![Timeline](docs/development/screenshots/timeline.png) |

## Optional MCP integration

Connect compatible assistants via the local read-only stdio server:

```sh
mindport connect codex        # also: claude, gemini, antigravity
```

`mindport connect` prints a reviewable configuration snippet—it **never** edits personal agent configuration files. The MCP server binds strictly to one Git project root and exposes 11 read-only tools:

`project_status`, `repository_map`, `search`, `dependencies`, `dependents`, `impact`, `task_list`, `task_details`, `resume`, `context`, and `handoff_preview`.

Output is capped to 24,000 UTF-8 bytes by default (validated range 512–64,000). See the [MCP integration guide](docs/mcp-integration.md) for details.

## Supported platforms

| Component | Linux x86_64 | Windows x86_64 | macOS Intel | macOS ARM64 | Python |
| --- | --- | --- | --- | --- | --- |
| Core CLI (stdlib only) | Verified (CI) | Verified (CI) | Verified (CI) | — | 3.11, 3.14 |
| Optional `mindport[mcp]` | Verified (CI) | Verified (CI) | Unsupported* | Historical pass† | 3.11, 3.14 |

\* The MCP SDK unconditionally pulls `pyjwt[crypto]`. Current `cryptography` releases (`51.0.1`) do not publish CPython 3.14 macOS Intel wheels, and the newest Intel wheel (`48.0.1`) has known advisories (`PYSEC-2026-3552`, `PYSEC-2026-3553`, `PYSEC-2026-3554`).
† Passed in earlier native CI runs (`51119835625` and `51124432667`); omitted from required final checks due to hosted runner capacity.

## Architecture overview

```
Git Repository ──► Scanner (repository.py) ──► SQLite Store (schema 3, store.py)
                                                 │
        ┌────────────────────────────────────────┼────────────────────┐
        ▼                                        ▼                    ▼
  Explore / Graph                         Continuity & Packs     MCP Server
  (explore.py)                          (continuity.py, packs.py) (mcp_server.py)
        │                                        │                    │
        └──────────────────┬─────────────────────┘                    ▼
                           ▼                                   Local stdio client
               CLI & 8-View Terminal UI                      (Codex / Claude / etc.)
              (cli.py, terminal.py)
```

## Privacy model & limitations

- **Local & offline:** The CLI makes no network calls and stores data outside the checkout (`$XDG_STATE_HOME/mindport` or `~/.local/state/mindport`, overridable via `MINDPORT_HOME`).
- **Secret screening is best-effort:** MindPort skips common secret filenames, sensitive markers, symlinks, binary data, and oversized files, but sensitive data can still appear in ordinary paths, source, or notes. Always inspect exports before sharing.
- **Static analysis scope:** Python AST import edges are static candidates, not runtime call graphs. Non-Python files receive file-level coverage.
- **Freshness:** Stale indexed facts are withheld until you run `mindport scan` again.
- **MCP boundary:** Local stdio transport does not prevent a consuming AI assistant from sending returned context to its model provider. Returned repository text is untrusted and not immune to prompt injection. MindPort is not an OS sandbox.

## Documentation

- [Technical case study](docs/case-study.md)
- [Architecture](docs/architecture.md) · [Storage & provenance contract](docs/contracts.md) · [Threat model](docs/threat-model.md)
- [CLI reference](docs/cli.md) · [Keyboard shortcuts](docs/keyboard-shortcuts.md)
- [Continuation tutorial](docs/continuation-tutorial.md) · [Exploration tutorial](docs/exploration-tutorial.md) · [Agent switching tutorial](docs/agent-switching-tutorial.md)
- [MCP integration guide](docs/mcp-integration.md) · [Analysis limitations](docs/analysis-limitations.md)
- [Independent foundation audit](docs/development/foundation-audit.md) · [Agent integration audit](docs/development/agent-integration-audit.md) · [Public release evidence](docs/development/public-release.md)
- [Launch kit](docs/launch/README.md) · [Changelog](CHANGELOG.md)

## Contributing & License

Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). MindPort is released under the [MIT License](LICENSE).
