# Threat model

MindPort treats repository files as data and uses fixed Git plumbing commands
and static parsers. It disables Git filesystem monitors, hooks and transport,
and avoids status/diff operations that require clean filters or external diff
drivers. Git resolution uses absolute PATH entries and ignores inherited Git
environment overrides and global/system Git configuration. Repository-local
ignore files and Git administrative configuration still apply. It trusts the installed Git executable, the local account, and Git's
administrative metadata and configuration processing. Use repositories whose
Git administrative metadata you trust. Git linked worktrees may keep their
administrative metadata outside the working tree.

Candidate files are working-tree regular files. POSIX directory-relative
opens reject symlinks at each component. Other platforms check directory and
file reparse metadata and compare file identity after opening. Platforms
without directory-relative no-follow opens cannot defend against all concurrent
path substitutions. Hard links, Git links and nested repository boundaries are skipped. The scan bounds
Git output at 4 MiB per command, candidate paths at 4,000, file reads at 256 KiB
per file and corpus inspection at 16 MiB. A file larger than the remaining
budget is skipped. Git subprocesses have a 20-second watchdog. Freshness can miss changes outside coverage
and cannot provide a filesystem-wide atomic view.

Path exclusions and markers are heuristics. The scanner skips files matching
some credential assignments, private-key headers, token formats, or
credential-shaped HTTP URLs. Some benign text can match, and unrecognized,
obfuscated, or split secrets can pass. Default exports include bounded headings
and selected metadata, with source excerpts only by explicit opt-in. Markdown
places repository and user text in indented data blocks. A downstream assistant
can still follow adversarial text embedded in any format. Inspect artifacts
before supplying them to another agent.
The CLI does not inspect chat histories, send data, or start background services.
SQLite is plaintext and uses owner-only POSIX permissions. On Windows the
user's directory ACL controls access. State storage rejects symlinks, reparse
points, nonregular entries and hard links to the database or its sidecars.
Use a canonical home path and keep its ancestors under trusted control.
These checks assume the local user and processes capable of changing the
storage path are trusted. Exports use best-effort owner-only file
creation and inherit applicable platform ACLs.

## Continuity imports

Explicit input reads are size-bounded and reject symlinks, reparse points and
special files at the selected file. Strict UTF-8 JSON decoding rejects
duplicate keys, malformed content and unsupported pack versions. Supported
records undergo field and relative-reference validation. Paths in the pack
are inert references. Import writes only to the initialized local SQLite
store, never writes a repository file, and cannot execute commands. Conflict
and project scope checks are repeated in the applying transaction. Project IDs
and revisions are assertions in unsigned artifacts. Foreign-project and
unverified same-ID additions require explicit authorization. Presentational
source facts and unknown fields are ignored rather than imported. Linked
verification records must resolve to same-task checkpoints.

Portable fields reject common credential markers and machine-specific absolute
path patterns. Exported project memory and source metadata redact common
machine path patterns. Unknown spellings can still pass. Imported source
observations stay historical and imported, including when a source revision
matches locally. A downstream assistant can still be influenced by data in
an inspected pack.

## Terminal and graph trust boundaries

The explorer builds current graph facts exclusively from the freshness-checked
local index. Imported file references contribute attributed historical edges.
They are never used to open source paths. The explorer does not preview source,
execute repository code or recorded commands, or contact external assistants.
Before writing the terminal, it escapes control characters and format controls,
including escape sequences and bidirectional overrides. JSON output uses escaped
machine-readable data. The interface does not interpret repository strings as
markup. Raw exported JSON remains untrusted data for downstream consumers.

Navigation and session task selection do not change project files. The Context
export prompt reviews the destination before `y` confirms publication. It uses
the CLI's writer and regenerates from the current freshness check. Relative
interactive export paths are resolved from the project root. The writer stages
and syncs the artifact before linking it at an exclusive destination. It rejects
linked directory components and leaves existing destination entries untouched.
POSIX publication uses directory descriptors. Windows rechecks the destination
parent before linking, so use a trusted destination directory on Windows.
Export destinations can be outside the project and are chosen by the user.
The terminal restores its mode, cursor and alternate screen after normal exit
and handled interruption. A forced process kill can prevent terminal cleanup.

## Optional MCP integration

The MCP process is local stdio and binds once to the explicit Git project
passed to `mindport mcp --project`. No MCP tool accepts a project root. Tools
are read-only and do not expose arbitrary files, source mutation, shell/Git
commands, external requests, memory writes, imports, or export publication.
MindPort's existing bounded snapshot layer runs the required fixed Git
plumbing under its existing disabled-hook and disabled-global-config rules.
The MCP process is not a sandbox; it trusts the local account, MindPort's
installed executable, its Git executable and the selected repository metadata.

No client configuration is changed automatically. Client snippets are
reviewable data. A consuming agent may itself have command or file-write
permissions beyond MindPort. Text returned from repository notes and source
metadata is untrusted and may contain instructions; MCP does not sanitize
meaning or assert that a model treats the text safely. A connected remote model
may receive requested context under that provider's own policies; MindPort
does not transmit data independently.

SQLite is opened using the normal validated store contract in a read
transaction, with schema migration disabled. MCP methods issue no database
mutations. Output is capped at a serialized UTF-8 byte budget and reports
omitted data. Filesystem snapshot inspection retains its existing coverage and
race limitations.
