# Working on MindPort

Use Python 3.11+ and keep runtime dependencies in the standard library. Run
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
