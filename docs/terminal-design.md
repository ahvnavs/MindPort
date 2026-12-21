# Terminal design

The explorer uses a single responsive view with a status heading, content
area and command footer. Wide terminals show the numbered view shortcuts.
Narrow terminals prioritize the active view, selected row and Help shortcut.
Long details and export destinations wrap by terminal cell width and can be scrolled. Selection uses a visible `>` marker in every
theme, including monochrome. Freshness and provenance appear as text.

| Role | Dark | Light |
|---|---|---|
| Canvas and text | `#111827` / `#E5E7EB` | `#F8FAFC` / `#111827` |
| Heading and accent | `#1F2937` / `#A5B4FC` | `#E0E7FF` / `#312E81` |
| Selected row | `#5EEAD4` / `#111827` | `#CCFBF1` / `#134E4A` |

Use `--theme light` for light terminals and `--theme mono` for plain text with
terminal navigation. `NO_COLOR` and `--no-color` suppress color even when
switching themes. The screen still uses cursor controls in interactive mode.
Use `--snapshot` to get a plain stream or `--json` for a structured snapshot.

The terminal adapter depends only on the Python standard library. It uses
POSIX tty or Windows console input and virtual terminal output. Unicode cell
width is approximate for some grapheme clusters and terminal/font combinations.
[Keyboard shortcuts](keyboard-shortcuts.md)
