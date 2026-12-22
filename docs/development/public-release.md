# Public Release Evidence — MindPort v0.1.0

## Release summary

- **Version:** `0.1.0` (`v0.1.0`)
- **Base verified commit:** `733d29b7023fad954d79073508dd09531ab74d74`
- **Repository:** https://github.com/ahvnavs/MindPort
- **Expected release URL:** https://github.com/ahvnavs/MindPort/releases/tag/v0.1.0
- **Expected website URL:** https://ahvnavs.github.io/MindPort/
- **Version consistency:** `pyproject.toml` (`0.1.0`) matches `src/mindport/__init__.py` (`0.1.0`).

## Prepared release artifacts & automation

- [`.github/workflows/release.yml`](../../.github/workflows/release.yml):
  triggered on `v*` tags; validates tag/package/runtime version consistency;
  builds wheel and source distribution; generates `SHA256SUMS.txt`; verifies
  clean core install and unit tests; refuses to overwrite existing release
  assets; publishes to GitHub Releases with minimal permissions.
- [`.github/workflows/pages.yml`](../../.github/workflows/pages.yml):
  stages `website/` plus actual terminal screenshots into `_site/` and deploys
  to GitHub Pages on pushes to `main`.
- [`website/`](../../website/): static HTML/CSS/JS product site with original
  SVG logo/favicon, light and dark themes, keyboard-accessible controls,
  reduced-motion support, and a clearly labeled simulated interactive demo.
- [`README.md`](../../README.md), [`CHANGELOG.md`](../../CHANGELOG.md),
  [`docs/case-study.md`](../case-study.md), and
  [`docs/launch/README.md`](../launch/README.md).

## Platform verification status

- **Core CLI (standard-library-only):** verified in CI run
  [`51137176572`](https://github.com/ahvnavs/MindPort/actions/runs/51137176572)
  on Linux x86_64, Windows x86_64, and macOS Intel with Python 3.11 and 3.14.
- **Optional `mindport[mcp]`:** verified in CI run `51137176572` on Linux
  x86_64 and Windows x86_64 with Python 3.11 and 3.14. Earlier macOS ARM64 runs
  passed (`51119835625`, `51124432667`). macOS Intel remains unsupported due to
  upstream `cryptography` wheel availability.

## Pending remote actions (require authenticated/networked host)

Because this sandbox environment has no GitHub CLI authentication and no
network access, the following final publication steps were not executed here:

1. Commit and push the release engineering changes to `main`.
2. Tag `v0.1.0` and push the tag to trigger `.github/workflows/release.yml`.
3. Confirm GitHub Pages deployment succeeds from `.github/workflows/pages.yml`.
4. Download the published wheel, sdist, and `SHA256SUMS.txt` from GitHub
   Releases, verify checksums, and install into a clean environment.
5. Open https://ahvnavs.github.io/MindPort/ in a browser to verify live
   rendering, interactive demo, and download links.

## Remaining documented limitations

- No native AI-client session (Codex, Claude Code, Gemini CLI, Antigravity) has
  been independently executed; verification is at the MCP protocol level and
  against official configuration formats.
- Static analysis covers Python AST import edges; other languages get
  file-level coverage.
- Secret screening is best-effort.
- MindPort is not an operating-system sandbox, and local MCP transport does not
  prevent a consuming assistant from sending returned context to its provider.
