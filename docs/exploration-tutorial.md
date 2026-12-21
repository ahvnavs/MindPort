# Explore a repository and continue a task

Use a disposable service fixture to try this workflow with known relationships.
Install MindPort into an environment with Python 3.11 or later and run the demo.

```sh
python -m pip install -e .
python examples/exploration_demo.py --keep /tmp/mindport-exploration --interactive
```

Choose a new output directory on your system. The demo initializes and scans a
synthetic Git repository. It records two tasks, checkpoints, a decision and an
attributed verification claim. Enter the repository subdirectory and set
`MINDPORT_HOME` to the sibling `state` directory to replay the commands.

1. Run `mindport map --depth 3` to see the Python service, tests and a TypeScript client file.
2. Run `mindport search refresh_token --type symbol` to locate the authentication definition.
3. Run `mindport dependencies service/auth.py` to see configuration and database imports. Follow `mindport trace service/auth.py --depth 4` to see the cache/database cycle.
4. Run `mindport impact service/auth.py`. Routes import authentication directly. The server and route test import it transitively. `tests/test_auth.py` matches a filename heuristic.
5. Inspect the Authenticator decision and active task with `mindport task show` and `mindport history`.
6. Preview `mindport resume --budget 16384`, then export to a fresh path with `mindport handoff --format json --output NEW_FILE`.
7. Open `mindport ui`. Use `/` and search for `refresh_token`, then Enter to inspect import directions. Press `5` for Tasks, `6` for Timeline and `7` for Context. Press `e` there to choose a destination, Enter to review it, and `y` to write a new handoff.

After edits, run `mindport scan` and press `r` in the explorer. JSON output is
available for scripted use, including `mindport ui --json` for a dashboard.
[Keyboard shortcuts](keyboard-shortcuts.md) · [Analysis limitations](analysis-limitations.md)
