# Static analysis and impact limitations

MindPort parses Python source with the standard-library AST. A candidate module
name comes from its indexed path. Conditional imports, relative imports and
import aliases are recorded with source locations. Ambiguous local modules
and package-member collisions remain unresolved. A dotted candidate under an
ambiguous ancestor or an indexed module that cannot act as its package also
remains unresolved. Local package layout is an approximation of the runtime
import path. Third-party and missing
targets also remain unresolved when the local index cannot identify them.

Python can resolve imports through runtime search paths, import hooks and
package initialization. Static import edges therefore have inference provenance.
Dynamic imports, call edges, dispatch, data flow and runtime coverage are
outside this analysis. TypeScript, JavaScript and other recognized languages
appear as files. Scan ceilings, exclusions, syntax errors and parser caps
affect coverage. A language count represents eligible indexed text.

Impact follows inbound static imports from explicitly selected files. A
transitively associated file has a bounded shortest path from an input.
Tests can come from such a path or an exact `test_<stem>` / `<stem>_test`
filename heuristic. A recorded decision or concern is a claim, and a checkpoint
blocker describes the state recorded at that checkpoint. Use these results to
decide what to inspect and verify independently.

The scan freshness contract covers the eligible working tree and Git index.
When it reports stale, code facts are withheld. An interactive screen labels
freshness as of the last check. The terminal checks periodically and on demand.
Depth and per-group output limits bound the analysis. Each reached file has
one shortest displayed explanation. An explicit self-import appears once at
the starting file. The revisit count includes converging
paths and repeated import occurrences. Cycles are reported for the traversed
portion of the import graph.
