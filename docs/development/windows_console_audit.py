"""Drive installed MindPort in an allocated native Windows console."""

from contextlib import contextmanager
import ctypes
import json
from ctypes import wintypes as w
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from test_intelligence_audit import Fixture


class Coord(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short)]


class Rectangle(ctypes.Structure):
    _fields_ = [(key, ctypes.c_short) for key in ("left", "top", "right", "bottom")]


class ScreenInfo(ctypes.Structure):
    _fields_ = [("size", Coord), ("cursor", Coord), ("attributes", w.WORD),
                ("window", Rectangle), ("max_size", Coord)]


class KeyEvent(ctypes.Structure):
    _fields_ = [("down", w.BOOL), ("repeat", w.WORD), ("virtual_key", w.WORD),
                ("scan_code", w.WORD), ("character", w.WCHAR), ("modifiers", w.DWORD)]


class InputRecord(ctypes.Structure):
    _fields_ = [("event_type", w.WORD), ("key", KeyEvent)]


class CursorInfo(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("visible", w.BOOL)]


def bindings():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    kernel.CreateFileW.restype = w.HANDLE
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    kernel.CloseHandle.restype = w.BOOL
    signatures = {
        "WriteConsoleInputW": [w.HANDLE, ctypes.POINTER(InputRecord), w.DWORD, ctypes.POINTER(w.DWORD)],
        "ReadConsoleOutputCharacterW": [w.HANDLE, w.LPWSTR, w.DWORD, Coord, ctypes.POINTER(w.DWORD)],
        "GetConsoleScreenBufferInfo": [w.HANDLE, ctypes.POINTER(ScreenInfo)],
        "GetConsoleMode": [w.HANDLE, ctypes.POINTER(w.DWORD)],
        "PeekConsoleInputW": [w.HANDLE, ctypes.POINTER(InputRecord), w.DWORD, ctypes.POINTER(w.DWORD)],
        "GetConsoleCursorInfo": [w.HANDLE, ctypes.POINTER(CursorInfo)],
    }
    for name, arguments in signatures.items():
        getattr(kernel, name).argtypes = arguments
        getattr(kernel, name).restype = w.BOOL
    return kernel


def check(result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())


def open_device(kernel, name):
    handle = kernel.CreateFileW(name, 0xC0000000, 3, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


@contextmanager
def console_fd(kernel, name, flags):
    handle = open_device(kernel, name)
    try:
        fd = msvcrt.open_osfhandle(handle, flags | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    try:
        yield handle, fd
    finally:
        os.close(fd)


def current_screen(kernel):
    # CPython's console stream is directional. Win32 supplies a read handle
    # to the active output buffer, including while alternate-screen mode is on.
    handle = open_device(kernel, "CONOUT$")
    try:
        info = ScreenInfo()
        check(kernel.GetConsoleScreenBufferInfo(handle, ctypes.byref(info)))
        length = info.size.x * (info.window.bottom - info.window.top + 1)
        data = ctypes.create_unicode_buffer(length + 1)
        copied = w.DWORD()
        check(kernel.ReadConsoleOutputCharacterW(handle, data, length,
                                                Coord(0, info.window.top), ctypes.byref(copied)))
        return data[:copied.value]
    finally:
        kernel.CloseHandle(handle)


def wait_for(kernel, child, expected):
    deadline = time.monotonic() + 15
    screen = ""
    while time.monotonic() < deadline:
        screen = current_screen(kernel)
        if expected in screen:
            return
        if child.poll() is not None:
            break
        time.sleep(0.06)
    raise AssertionError((expected, child.poll(), screen[:2000]))


def send(kernel, handle, text):
    events = (InputRecord * len(text))(
        *(InputRecord(1, KeyEvent(True, 1, ord(ch.upper()) if ch.isascii() else 0, 0, ch, 0))
          for ch in text)
    )
    count = w.DWORD()
    check(kernel.WriteConsoleInputW(handle, events, len(events), ctypes.byref(count)))
    assert count.value == len(events)


def run(fixture):
    kernel = bindings()
    kernel.FreeConsole()
    if not kernel.AllocConsole():
        raise RuntimeError(f"Windows runner could not allocate a native console: {ctypes.get_last_error()}")
    try:
        with (console_fd(kernel, "CONIN$", os.O_RDONLY) as (input_handle, source),
              console_fd(kernel, "CONOUT$", os.O_WRONLY) as (output_handle, output)):
            original = [w.DWORD(), w.DWORD()]
            for handle, mode in zip((input_handle, output_handle), original):
                check(kernel.GetConsoleMode(handle, ctypes.byref(mode)))
            before_cursor = CursorInfo()
            check(kernel.GetConsoleCursorInfo(output_handle, ctypes.byref(before_cursor)))
            env = {key: value for key, value in fixture.env.items() if key not in ("CI", "TERM")}
            child = subprocess.Popen([*fixture.command, "ui", "--no-color"], cwd=fixture.root,
                                     env=env, stdin=source, stdout=output, stderr=output)
            try:
                wait_for(kernel, child, "Harden engine rotation")
                for keys, expected in (
                    ("2", "MindPort / Repository"), ("/refreshToken\r", "exact match"),
                    ("\r", "MindPort / Relationships"), ("5", "MindPort / Tasks"),
                    ("6", "MindPort / Timeline"), ("7", "Resume"),
                ):
                    send(kernel, input_handle, keys)
                    wait_for(kernel, child, expected)
                send(kernel, input_handle, "e../windows-audit.json\r")
                wait_for(kernel, child, "Create a new JSON handoff")
                destination = fixture.root.parent / "windows-audit.json"
                assert not destination.exists()
                send(kernel, input_handle, "y")
                wait_for(kernel, child, "Wrote")
                assert json.loads(destination.read_bytes())["type"] == "handoff"
                send(kernel, input_handle, "8")
                wait_for(kernel, child, "MindPort / Help")
                send(kernel, input_handle, "q" + "z" * 32)
                assert child.wait(timeout=10) == 0
                queued = w.DWORD()
                pending = (InputRecord * 64)()
                check(kernel.PeekConsoleInputW(input_handle, pending, len(pending), ctypes.byref(queued)))
                assert all(record.event_type != 1 or record.key.character != "z"
                           for record in pending[:queued.value]), "console keystrokes remained queued"
                for handle, mode in zip((input_handle, output_handle), original):
                    actual = w.DWORD()
                    check(kernel.GetConsoleMode(handle, ctypes.byref(actual)))
                    assert actual.value == mode.value, (actual.value, mode.value)
                after_cursor = CursorInfo()
                check(kernel.GetConsoleCursorInfo(output_handle, ctypes.byref(after_cursor)))
                assert after_cursor.visible == before_cursor.visible
                assert "MindPort / Help" not in current_screen(kernel)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
    finally:
        kernel.FreeConsole()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        fixture = Fixture(Path(temporary).resolve(), [shutil.which("mindport")])
        fixture.memory()
        run(fixture)
    print("Native Windows console: eight views, input, output flags, cursor and alternate screen verified.")
