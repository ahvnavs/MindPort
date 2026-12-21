"""Keyboard explorer with a standard-library terminal adapter."""

from collections import deque
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from time import monotonic
import unicodedata

from . import continuity, packs, store
from .explore_cli import describe_edge, graph_from, load
from .presentation import print_text, safe_text, write_export
from .repository import MindPortError

VIEWS = ("Home", "Repository", "Relationships", "Search", "Tasks", "Timeline", "Context", "Help")
PALETTES = {
    "dark": ("38;2;229;231;235;48;2;17;24;39", "38;2;165;180;252;48;2;31;41;55", "38;2;17;24;39;48;2;94;234;212"),
    "light": ("38;2;17;24;39;48;2;248;250;252", "38;2;49;46;129;48;2;224;231;255", "38;2;19;78;74;48;2;204;251;241"),
}
HELP = [
    "1–8 Views   Tab / Shift+Tab Next / previous view",
    "Up/Down Move or scroll   Enter Open / expand   Esc Back",
    "/ Search   n / p Next / previous result page",
    "r Refresh from disk   t Theme   ? Help   q Quit",
    "Context: b Change byte budget   e Review JSON handoff export",
    "Freshness is checked at startup, periodically, on refresh, and when opening context.",
    "Run mindport scan in your shell to rebuild the saved index, then press r.",
    "Repository source is never previewed. MindPort works locally and runs no recorded commands.",
    "Imports show static Python relationships. Other languages have file-level coverage.",
    "Use mindport ui --snapshot or --json for a non-interactive Home view.",
]


def home(graph):
    selection = graph.tasks["selected_task"]
    task = graph.nodes.get(f"task:{selection}", {}).get("record")
    latest = graph.latest_checkpoints.get(selection)
    return {"project": graph.status["project"], "freshness": graph.status["freshness"],
            "selected_task": task, "checkpoint": latest or None,
            "shortcuts": list(VIEWS)}


def home_text(data):
    yield f"Project  {data['project']['name']}"
    yield f"Index at last check  {data['freshness']}"
    if data["freshness"] != "fresh":
        yield "Run mindport scan, then press r to refresh."
    task = data["selected_task"]
    if not task:
        yield "No task selected. Use mindport task start to record your goal."
        return
    yield f"Selected task  {task['title']} [{task['state']}, {task['provenance']}]"
    latest = data["checkpoint"]
    if latest:
        yield f"Progress [{latest['provenance']}]  {latest['summary']}"
        for key in ("completed", "unfinished", "blockers", "next_action"):
            if latest.get(key):
                yield f"{key.replace('_', ' ').capitalize()}  {latest[key]}"
    else:
        yield "No checkpoint recorded."
    for criterion in task["criteria"]:
        yield f"Acceptance criterion  {criterion}"


def format_record(record):
    return json.dumps(record, ensure_ascii=False, indent=2).split("\n")


def cell_width(character):
    if unicodedata.combining(character):
        return 0
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def cell_wrap(value, width):
    text = safe_text(value)
    if not text:
        yield ""
        return
    while text:
        size = 0
        end = 0
        space = 0
        seen_text = False
        for character in text:
            cells = cell_width(character)
            if end and size + cells > width:
                break
            size += cells
            end += 1
            if character == " ":
                if seen_text:
                    space = end
            else:
                seen_text = True
        split = space if end < len(text) and space else end
        yield text[:split].rstrip()
        text = text[split:].lstrip()


def fit(value, width):
    result = []
    size = 0
    for character in safe_text(value):
        next_size = size + cell_width(character)
        if next_size > width:
            break
        result.append(character)
        size = next_size
    return "".join(result) + " " * (width - size)


class Session:
    def __init__(self, root, graph, theme="dark", allow_color=True):
        self.root = root
        self.graph = graph
        self.theme = theme
        self.allow_color = allow_color
        self.view = 0
        self.index = 0
        self.offset = 0
        self.stack = []
        self.detail = None
        self.subject = None
        self.query = ""
        self.search_results = []
        self.search_omitted = 0
        self.search_error = ""
        self.expanded = {"directory:."}
        self.task_id = graph.tasks["selected_task"]
        self.budget = 8192
        self.artifact = None
        self.context_error = ""
        self.message = ""
        self.input_mode = None
        self.input_text = ""
        self.export_target = None

    def adopt(self, graph):
        self.graph = graph
        self.artifact = None
        self.detail = None
        self.stack.clear()
        if self.subject not in self.graph.nodes:
            self.subject = None
        if f"task:{self.task_id}" not in self.graph.nodes:
            self.task_id = self.graph.tasks["selected_task"]
        self.search()
        self.message = f"Index checked: {self.graph.status['freshness']}"

    def refresh(self):
        self.adopt(load(self.root))

    def changed(self, observation, status):
        previous = self.graph.status
        return (store.signature(*observation) != self.graph.observation_signature or
                any(status[field] != previous[field] for field in ("freshness", "scanned_at", "indexed_revision")))

    def check_freshness(self):
        with store.connect(self.root, migrate=False) as db:
            observation = continuity.observation(self.root)
            inspection = store.inspect(db, self.root, observation)
            if not self.changed(observation, inspection[0]):
                return
            self.adopt(graph_from(db, self.root, observation, inspection))
        self.navigate(self.view, remember=False)

    def search(self):
        self.search_results = []
        self.search_omitted = 0
        self.search_error = ""
        if self.query:
            try:
                result = self.graph.search(self.query, limit=200)
            except MindPortError as error:
                self.search_error = str(error)
            else:
                self.search_results = result["results"]
                self.search_omitted = result["omitted"]

    def context(self, handoff=False):
        if self.task_id is None:
            raise MindPortError("Select a task in Tasks or start one from the shell.")
        with store.connect(self.root, migrate=False) as db:
            observation = continuity.observation(self.root)
            inspection = store.inspect(db, self.root, observation)
            if self.changed(observation, inspection[0]):
                self.adopt(graph_from(db, self.root, observation, inspection))
            return packs.build(db, self.root, self.task_id, self.budget,
                               markdown=False, handoff=handoff, observation=observation)

    def navigate(self, view, remember=True):
        if remember:
            self.stack.append((self.view, self.index, self.offset, self.detail, self.subject))
            self.stack = self.stack[-32:]
        self.view = view
        self.index = self.offset = 0
        self.detail = None
        if view == 6:
            self.preview_context()

    def preview_context(self):
        self.context_error = ""
        self.artifact = None
        try:
            self.artifact = self.context()
        except MindPortError as error:
            self.context_error = str(error)

    def tree(self):
        pending = [(0, "directory:.")]
        while pending:
            level, key = pending.pop()
            node = self.graph.nodes[key]
            children = self.graph.children[key]
            if level:
                marker = "−" if key in self.expanded else "+" if children else " "
                yield key, "  " * (level - 1) + f"{marker} {node['label']} [{node['type']}]"
            if key in self.expanded:
                pending.extend((level + 1, item["to"]) for item in reversed(children))

    def content(self):
        graph = self.graph
        if self.detail and self.detail.startswith("links:"):
            key = self.detail.removeprefix("links:")
            node = graph.nodes[key]
            rows = [(item["to"], describe_edge(item)) for item in graph.children[key]]
            rows.extend((item["from"], describe_edge(item))
                        for item in graph.associations.get(node.get("path"), ()))
            return [f"References for {node['label']}"], rows
        if self.detail:
            node = graph.nodes.get(self.detail)
            if not node:
                return ["This item is unavailable after refresh."], []
            lines = format_record(node.get("record", node))
            rows = [(item["to"], describe_edge(item)) for item in graph.children[self.detail]]
            rows.extend((item["from"], describe_edge(item))
                        for item in graph.associations.get(node.get("path"), ()))
            if rows:
                lines.extend(["", "References • Enter opens links"])
            return lines, rows
        if self.view == 0:
            return list(home_text(home(graph))), []
        if self.view == 1:
            return ["Enter expands a row. Right inspects it.",
                    "No indexed files. Run mindport scan." if not graph.files else f"{len(graph.files)} indexed files"], list(self.tree())
        if self.view == 2:
            node = graph.nodes.get(self.subject)
            if not node:
                return ["Choose a file in Repository and press → to inspect its imports."], []
            path = node["path"]
            rows = [(f"file:{item['to']}", "Outgoing  " + describe_edge(item)) for item in graph.outgoing[path]]
            rows.extend((f"file:{item['from']}", "Incoming  " + describe_edge(item)) for item in graph.incoming[path])
            rows.extend(("", "Unresolved outgoing  " + describe_edge(item)) for item in graph.unresolved[path])
            rows.extend((item["from"], describe_edge(item)) for item in graph.associations[path])
            return [f"{path}  •  {node.get('semantic_status', node['type'])}",
                    "Static import directions and recorded associations" if rows else "No indexed imports or recorded associations.",
                    "Enter follows a reference. Right inspects the selected file."], rows
        if self.view == 3:
            headline = self.search_error or (f"Search: {self.query}" if self.query else "Press / to enter a search.")
            if self.query and not self.search_results and not self.search_error:
                headline += "  •  No results."
            if self.search_omitted:
                headline += f"  •  {self.search_omitted} omitted"
            return [headline], [(item["id"], f"{item['type']}  {item['label']}  [{item['match']}, {item['provenance']}]")
                                for item in self.search_results]
        if self.view == 4:
            return ["Enter inspects a task. s uses it for this session's Context view."
                    if graph.tasks["tasks"] else "No tasks recorded. Use mindport task start."], [
                (f"task:{task['id']}", f"{task['title']} [{task['state']}, {task['provenance']}]"
                 + (" • context task" if task["id"] == self.task_id else ""))
                for task in graph.tasks["tasks"]]
        if self.view == 5:
            rows = [(f"{item['kind']}:{item['id']}", f"{item['created_at']}  {item['kind']}  "
                     f"{graph.nodes[key]['label']} [{item['provenance']}]")
                    for item in graph.history for key in [f"{item['kind']}:{item['id']}"]]
            return ["Chronological recorded history" if rows else "No history yet. Record a checkpoint or evidence."], rows
        if self.view == 6:
            lines = [f"Budget  {self.budget} bytes   b Change   e Export handoff"]
            if self.artifact:
                artifact = json.loads(self.artifact)
                lines.append(f"Resume  {len(self.artifact)} bytes  •  JSON")
                lines.append(f"Task provenance  {artifact['task_provenance']}  •  Index  {artifact['status']['freshness']}")
                omissions = [f"{key} ({value})" for key, value in artifact["omitted"].items()
                             if isinstance(value, int) and value]
                lines.append("Omissions  " + ", ".join(omissions) if omissions else
                             "See artifact for omission counts.")
                lines.extend(format_record(artifact))
            elif self.context_error:
                lines.append(self.context_error)
            return lines, []
        return HELP, []

    def open(self, key, inspect=False):
        if not key:
            return
        node = self.graph.nodes[key]
        if self.view == 1 and not self.detail and not inspect and self.graph.children[key]:
            if key in self.expanded:
                self.expanded.remove(key)
            else:
                self.expanded.add(key)
            return
        if "path" in node and node["type"] in ("file", "module", "symbol") and (not inspect or self.view == 1):
            self.navigate(2)
            self.subject = key
            return
        self.navigate(self.view)
        self.detail = key

    def prompt(self, mode):
        self.input_mode = mode
        self.input_text = ""

    def enter_input(self):
        mode, value = self.input_mode, self.input_text
        self.input_mode = None
        if mode == "Search":
            self.query = value
            self.navigate(3)
            self.search()
        elif mode == "Budget in bytes":
            if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= packs.MAX_BYTES:
                raise MindPortError("Enter a budget from 1 to 1048576.")
            self.budget = int(value)
            self.navigate(6, remember=False)
        elif value:
            try:
                target = Path(value).expanduser()
            except RuntimeError:
                raise MindPortError("The export path names an unknown home directory.") from None
            if not target.is_absolute():
                target = self.root / target
            self.export_target = target
            self.offset = 0

    def confirm_export(self):
        target = self.export_target
        self.export_target = None
        payload = self.context(handoff=True)
        size = write_export(target, payload)
        self.message = f"Wrote {size} bytes to {target}"

    def handle(self, key):
        if key in ("EOF", "CTRL_C"):
            return False
        if self.export_target is not None:
            if key == "y":
                self.confirm_export()
            elif key == "ESC":
                self.export_target = None
            elif key in ("UP", "DOWN"):
                self.offset = max(0, self.offset + (1 if key == "DOWN" else -1))
            return True
        if self.input_mode:
            if key == "ESC":
                self.input_mode = None
            elif key == "ENTER":
                self.enter_input()
            elif key == "BACKSPACE":
                self.input_text = self.input_text[:-1]
            elif len(key) == 1 and key.isprintable() and len(self.input_text) < 512:
                self.input_text += key
            return True
        if key == "q":
            return False
        if key in ("TAB", "BACKTAB"):
            self.navigate((self.view + (1 if key == "TAB" else -1)) % len(VIEWS))
        elif key in tuple("12345678"):
            self.navigate(int(key) - 1)
        elif key == "?":
            self.navigate(7)
        elif key == "/":
            self.prompt("Search")
        elif key == "r":
            self.refresh()
            self.navigate(self.view, remember=False)
        elif key == "t":
            themes = ("dark", "light", "mono")
            self.theme = themes[(themes.index(self.theme) + 1) % len(themes)]
            self.message = f"Theme: {self.theme}" if self.allow_color else "Theme: monochrome (color disabled)"
        elif key in ("ESC", "LEFT") and self.stack:
            self.view, self.index, self.offset, self.detail, self.subject = self.stack.pop()
            if self.view == 6 and not self.detail:
                self.preview_context()
        elif self.view == 6 and not self.detail and key in ("b", "e"):
            self.prompt("Budget in bytes" if key == "b" else "Export new JSON handoff to path (Enter reviews)")
        else:
            lines, rows = self.content()
            if key in ("UP", "DOWN"):
                step = -1 if key == "UP" else 1
                if rows and (not self.detail or self.detail.startswith("links:")):
                    self.index = min(len(rows) - 1, max(0, self.index + step))
                else:
                    self.offset = max(0, self.offset + step)
            elif key in ("n", "p"):
                step = 10 if key == "n" else -10
                if rows and (not self.detail or self.detail.startswith("links:")):
                    self.index = min(len(rows) - 1, max(0, self.index + step))
                else:
                    self.offset = max(0, self.offset + step)
            elif rows and key in ("ENTER", "RIGHT", "s"):
                if key == "ENTER" and self.detail and not self.detail.startswith("links:"):
                    detail = self.detail
                    self.navigate(self.view)
                    self.detail = "links:" + detail
                    return True
                row, _ = rows[min(self.index, len(rows) - 1)]
                if key == "s" and self.view == 4 and not self.detail:
                    self.task_id = self.graph.nodes[row]["record"]["id"]
                    self.message = "Context task selected for this session."
                elif key != "s":
                    self.open(row, inspect=key == "RIGHT")
        return True

    def render(self, width, height):
        width = max(1, width - 1)
        height = max(1, height)
        colors = PALETTES.get(self.theme) if self.allow_color else None

        def line(value, style=0):
            value = fit(value, width)
            return f"\x1b[{colors[style]}m{value}\x1b[0m" if colors else value

        lines, rows = self.content()
        header = f"MindPort / {VIEWS[self.view]}   •   index {self.graph.status['freshness']} at last check"
        shortcuts = "  ".join(f"{index} {name}" for index, name in enumerate(VIEWS, 1))
        footer = (f"{self.input_mode}> {self.input_text}" if self.input_mode else
                  self.message or "Tab Views  Up/Down Move  Enter Open  / Search  ? Help  q Quit")
        if self.export_target is not None:
            lines, rows = ["Create a new JSON handoff", str(self.export_target)], []
            footer = "y Write  Esc Cancel  Up/Down Scroll"
        if height <= 3:
            return "\r\n".join([line(header, 1), line(footer, 1)][:height])
        screen = [line(header, 1)]
        if width >= 78 and height >= 7:
            screen.append(line(shortcuts, 1))
        available = height - len(screen) - 1
        wrapped = [part for value in lines for part in cell_wrap(value, width)]
        if rows and (not self.detail or self.detail.startswith("links:")):
            introduction = wrapped[:min(3, max(0, available - 1))]
            screen.extend(line(value) for value in introduction)
            count = available - len(introduction)
            self.index = min(len(rows) - 1, self.index)
            start = min(max(0, self.index - count + 1), max(0, len(rows) - count))
            for index, (_, value) in enumerate(rows[start:start + count], start):
                screen.append(line(("> " if index == self.index else "  ") + value,
                                   2 if index == self.index else 0))
        else:
            wrapped.extend(part for _, label in rows for part in cell_wrap(label, width))
            self.offset = min(self.offset, max(0, len(wrapped) - available))
            screen.extend(line(value) for value in wrapped[self.offset:self.offset + available])
        screen.extend(line("") for _ in range(height - len(screen) - 1))
        screen.append(line(footer, 1))
        return "\r\n".join(screen)

ESCAPES = {"[A": "UP", "[B": "DOWN", "[C": "RIGHT", "[D": "LEFT", "[Z": "BACKTAB",
           "OA": "UP", "OB": "DOWN", "OC": "RIGHT", "OD": "LEFT"}
KEYS = {"\r": "ENTER", "\n": "ENTER", "\t": "TAB", "\x7f": "BACKSPACE",
        "\b": "BACKSPACE", "\x03": "CTRL_C", "\x04": "EOF", "\x1b": "ESC"}


@contextmanager
def terminal_input():
    """Enable VT output on Windows and noncanonical input on POSIX."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import msvcrt
        import time

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetConsoleMode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.FlushConsoleInputBuffer.argtypes = (wintypes.HANDLE,)
        handle = msvcrt.get_osfhandle(sys.stdout.fileno())
        input_handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        mode = wintypes.DWORD()
        if not kernel.GetConsoleMode(handle, ctypes.byref(mode)) or not kernel.SetConsoleMode(handle, mode.value | 5):
            raise MindPortError("This console cannot enable terminal controls. Use mindport ui --snapshot.")

        def key():
            if not msvcrt.kbhit():
                time.sleep(0.05)
                return None
            value = msvcrt.getwch()
            if value in ("\x00", "\xe0"):
                return {"H": "UP", "P": "DOWN", "M": "RIGHT", "K": "LEFT",
                        "\x0f": "BACKTAB"}.get(msvcrt.getwch())
            return KEYS.get(value, value)

        try:
            yield key
        finally:
            kernel.FlushConsoleInputBuffer(input_handle)
            kernel.SetConsoleMode(handle, mode.value)
        return

    import codecs
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    decoder = codecs.getincrementaldecoder(sys.stdin.encoding or "utf-8")(errors="replace")
    pending = deque()
    escape = None
    pasting = False

    def key():
        nonlocal escape, pasting
        if not pending:
            if not select.select([fd], [], [], 0.035 if escape is not None else 0.2)[0]:
                if escape is not None:
                    value, escape = escape, None
                    return "ESC" if not value and not pasting else None
                return None
            block = os.read(fd, 256)
            if not block:
                return "EOF"
            pending.extend(decoder.decode(block))
        while pending:
            value = pending.popleft()
            if escape is not None:
                escape += value
                if escape == "[200~":
                    pasting, escape = True, None
                    continue
                if escape == "[201~":
                    pasting, escape = False, None
                    continue
                if len(escape) > 1 and ("@" <= value <= "~" or len(escape) >= 16):
                    result, escape = ESCAPES.get(escape), None
                    if not pasting:
                        return result
                elif len(escape) == 1 and value not in "[O":
                    escape = None
                continue
            if value == "\x1b":
                escape = ""
            elif pasting:
                if value.isprintable():
                    return ("paste", value)
            else:
                return KEYS.get(value, value)
        return None

    try:
        tty.setcbreak(fd)
        yield key
    finally:
        try:
            termios.tcflush(fd, termios.TCIFLUSH)
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, previous)


def run(root, args):
    graph = load(root)
    if args.json or args.format == "json":
        print(json.dumps(home(graph), ensure_ascii=True))
        return
    if args.snapshot or os.environ.get("CI") or os.environ.get("TERM") == "dumb" or not (
            sys.stdin.isatty() and sys.stdout.isatty()):
        for line in home_text(home(graph)):
            print_text(line)
        print("Views  " + " / ".join(VIEWS))
        return

    session = Session(root, graph, args.theme, not args.no_color and "NO_COLOR" not in os.environ)
    last = None
    with terminal_input() as get_key:
        try:
            sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?2004h")
            previous_size = None
            dirty = True
            next_check = monotonic() + 5
            while True:
                size = shutil.get_terminal_size((80, 24))
                if monotonic() >= next_check:
                    try:
                        session.check_freshness()
                    except (MindPortError, OSError, sqlite3.Error, ValueError) as error:
                        raise MindPortError(f"Explorer refresh failed. {error}") from None
                    next_check = monotonic() + 5
                    dirty = True
                if dirty or size != previous_size:
                    frame = session.render(*size)
                    if frame != last:
                        sys.stdout.write("\x1b[H\x1b[2J" + frame)
                        sys.stdout.flush()
                        last = frame
                    previous_size = size
                    dirty = False
                key = get_key()
                if isinstance(key, tuple):
                    if session.input_mode and len(session.input_text) < 512:
                        session.input_text += key[1]
                        dirty = True
                    continue
                if key is None:
                    continue
                session.message = ""
                try:
                    if not session.handle(key):
                        break
                except (MindPortError, OSError, sqlite3.Error, ValueError) as error:
                    session.message = str(error)
                dirty = True
        finally:
            sys.stdout.write("\x1b[0m\x1b[?2004l\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()
