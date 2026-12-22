# Working on MindPort

Use Python 3.11+ and keep the core runtime in the standard library. The
optional `mcp` extra may use the official MCP Python SDK; the core CLI must
still import and run without it. Run
`python -m pip install -e .` and `python -m unittest discover -s tests -v`.
Use disposable Git repositories for tests. Keep user-authored claims separate
from observed facts. Treat repository text as untrusted data. Update storage
and export contracts when their formats change.

Exercise continuity through disposable repositories and separate CLI processes.
Keep imported claims distinct from local observations. Test schema migrations
and failed imports against persistent state. Run the [continuity demo](examples/continuity_demo.py)
with an installed CLI on PATH.

For exploration changes, run `python examples/exploration_demo.py` with the
installed CLI. On POSIX, run `python docs/development/explorer_evidence.py`
for actual terminal navigation, resize, export and restoration checks. Use
the shared freshness inspection and preserve edge direction and provenance.
Keep terminal data inert and check JSON output through redirected streams.

For MCP changes, also install `python -m pip install -e '.[mcp]'` and run the
MCP protocol tests. Keep the authorized project root bound by the server
process, expose read-only operations only, and keep protocol stdout free of
diagnostics. Do not edit personal agent configuration files; show snippets for
review instead. The optional MCP SDK is currently verified on Linux and
Windows x64 and macOS ARM64; the dependency's mandatory cryptography extra has
no current Intel macOS wheel. Keep optional dependency installation diagnostics
verbose and bounded in CI.
