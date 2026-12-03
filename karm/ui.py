"""Small terminal output helpers (colors, prompts) with zero dependencies."""

from __future__ import annotations

import os
import sys

_COLORS = {
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "dim": "2",
    "bold": "1",
}

_enabled: bool | None = None


def _enable_windows_ansi() -> bool:
    """Turn on ANSI escape processing in the Windows console, if possible."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def colors_enabled() -> bool:
    global _enabled
    if _enabled is None:
        if os.environ.get("NO_COLOR") or os.environ.get("KARM_NO_COLOR"):
            _enabled = False
        elif os.environ.get("FORCE_COLOR"):
            _enabled = True
        else:
            _enabled = sys.stdout.isatty() and _enable_windows_ansi()
    return _enabled


def set_colors(enabled: bool) -> None:
    global _enabled
    _enabled = enabled


_CONTROL = None


def clean(text: str) -> str:
    """Replace control characters so untrusted text can't inject terminal escapes."""
    global _CONTROL
    if _CONTROL is None:
        import re

        _CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
    return _CONTROL.sub("?", text)


def paint(text: str, *styles: str) -> str:
    if not colors_enabled() or not styles:
        return text
    codes = ";".join(_COLORS[s] for s in styles if s in _COLORS)
    return f"\033[{codes}m{text}\033[0m"


_quiet = False


def _sym(fancy: str, plain: str) -> str:
    """Use a Unicode symbol only if the console encoding can display it."""
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        fancy.encode(encoding)
        return fancy
    except (UnicodeEncodeError, LookupError):
        return plain


def set_quiet(quiet: bool) -> None:
    global _quiet
    _quiet = quiet


def info(message: str = "") -> None:
    if not _quiet:
        print(message)


def success(message: str) -> None:
    if not _quiet:
        print(paint(_sym("✔ ", "+ "), "green") + message)


def warn(message: str) -> None:
    print(paint("! ", "yellow") + message, file=sys.stderr)


def error(message: str) -> None:
    print(paint(_sym("✖ ", "x "), "red") + message, file=sys.stderr)


def heading(message: str) -> None:
    info(paint(message, "bold", "cyan"))


def ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        value = ""
    return value or (default or "")


def confirm(prompt: str, default: bool = False) -> bool:
    hint = "Y/n" if default else "y/N"
    try:
        value = input(f"{prompt} [{hint}]: ").strip().lower()
    except EOFError:
        return default
    if not value:
        return default
    return value in ("y", "yes")
