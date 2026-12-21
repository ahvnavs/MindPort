# Product definition

MindPort helps a developer reconstruct enough project context to start a task
in another AI coding tool. The primary workflow is initialize, scan, record
decisions, retrieve evidence for a task, and preview or export the brief.
A useful handoff includes pointers to files and symbols the recipient can
verify, recent repository state, and human decisions with explicit provenance.

This milestone consists of the local CLI and persistent store. Success means
a fresh recipient can identify where to begin and which decisions constrain
the work using a materially smaller export than the eligible repository corpus.

## Capability matrix

| Area | Coverage | Evidence |
|---|---|---|
| Repository map | Git-visible eligible text across recognized and unrecognized languages | Observed file metadata and directory containment |
| Semantic graph | Python modules, classes, functions, methods and static imports | AST locations and constrained local module resolution |
| Unified search | Code names and local or imported engineering memory | Lexical match explanation and provenance per hit |
| Dependency exploration | Incoming and outgoing imports, cycles, unresolved candidates | Bounded file paths and attributed import edges |
| Change impact | Indexed dependents, task and decision references, blocker claims, possible tests | Import paths, recorded references and labeled filename heuristics |
| Terminal | Home, Repository, Relationships, Search, Tasks, Timeline, Context, Help | Shared engine data, private session navigation, and an explicit export review |
| Continuity | Checkpoint and inspect task history, generate resume, export handoff | Stored claims, attributed historical evidence and fresh local observations |
