# Explorer keyboard shortcuts

| Keys | Action |
|---|---|
| `1`–`8` | Home, Repository, Relationships, Search, Tasks, Timeline, Context, Help |
| Tab / Shift+Tab | Move to the next or previous view |
| ↑ / ↓ | Select a row or scroll details |
| `n` / `p` | Move or scroll ten rows |
| Enter | Expand a directory or open a result, task, record or reference |
| → | Inspect selected repository or relationship data |
| Esc / ← | Return to the preceding view. Esc cancels a prompt. |
| `/` | Enter a search query |
| `r` | Recheck the saved scan and reload memory |
| `s` | Use the highlighted task for Context during this session |
| `b` | Enter a byte budget in Context |
| `e` | Enter a new export path in Context. Enter reviews the destination and `y` confirms publication. |
| `t` | Cycle dark, light and monochrome |
| `?` | Open Help |
| `q` / Ctrl+C / Ctrl+D | Quit, interrupt, or exit on end of input |

Run `mindport scan` from the shell to rebuild a stale index. Navigation inside
the explorer does not write repository files. Use `mindport ui --snapshot` for
a non-interactive Home view.
