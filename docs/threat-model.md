# Threat model

MindPort treats repository files as data and uses fixed Git plumbing commands
and static parsers. It disables Git filesystem monitors, hooks and transport,
and avoids status/diff operations that require clean filters or external diff
drivers. It trusts the installed Git executable, the local account, and Git's
administrative metadata and configuration processing. Use repositories whose
Git administrative metadata you trust. Git linked worktrees may keep their
administrative metadata outside the working tree.

Candidate files are working-tree regular files. POSIX directory-relative
opens reject symlinks at each component. Other platforms check directory and
file reparse metadata and compare file identity after opening. Platforms
without directory-relative no-follow opens cannot defend against all concurrent
path substitutions. Hard links and Git links are skipped. The scan bounds
Git output at 4 MiB per command, candidate paths at 4,000, file reads at 256 KiB
per file and corpus inspection at 16 MiB, with an additional read of at most
one file when approaching the limit. Freshness can miss changes outside coverage
and cannot provide a filesystem-wide atomic view.

Path exclusions and markers are heuristics. Every brief can carry untrusted
metadata or human-authored text. Review handoffs before transferring them.
The CLI does not inspect chat histories, send data, or start background services.
SQLite is plaintext and uses owner-only POSIX permissions. On Windows the
user's directory ACL controls access. Exports use best-effort owner-only file
creation and inherit applicable platform ACLs.
