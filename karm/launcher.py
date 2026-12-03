"""Opening workspace items: websites, applications, folders and files."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from karm.config import Item

# Friendly browser aliases -> names understood by the ``webbrowser`` module
# or executables we can look for on PATH / in common install locations.
BROWSER_ALIASES = {
    "chrome": ["chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"],
    "edge": ["msedge", "microsoft-edge", "microsoft-edge-stable"],
    "firefox": ["firefox"],
    "brave": ["brave", "brave-browser"],
    "opera": ["opera"],
    "vivaldi": ["vivaldi"],
    "safari": ["safari"],
}

_WINDOWS_BROWSER_PATHS = {
    "chrome": [r"Google\Chrome\Application\chrome.exe"],
    "edge": [r"Microsoft\Edge\Application\msedge.exe"],
    "firefox": [r"Mozilla Firefox\firefox.exe"],
    "brave": [r"BraveSoftware\Brave-Browser\Application\brave.exe"],
    "opera": [r"Opera\launcher.exe", r"Programs\Opera\launcher.exe"],
    "vivaldi": [r"Vivaldi\Application\vivaldi.exe"],
}


@dataclass
class LaunchResult:
    item: Item
    ok: bool
    message: str = ""


def _windows_browser_exe(alias: str) -> str | None:
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for root in filter(None, roots):
        for rel in _WINDOWS_BROWSER_PATHS.get(alias, []):
            candidate = Path(root) / rel
            if candidate.is_file():
                return str(candidate)
    return None


def resolve_browser(name: str | None) -> list[str] | None:
    """Return a command prefix for a browser, or ``None`` for the system default.

    ``name`` may be an alias (``chrome``), an executable on PATH, or a full
    path to a browser executable (optionally with extra arguments).
    """
    if not name or name.lower() in ("default", "system"):
        return None
    parts = shlex.split(name, posix=os.name != "nt")
    if not parts:
        return None
    head = parts[0].strip('"')
    if Path(head).is_file():
        return [head, *parts[1:]]
    alias = head.lower()
    for exe in BROWSER_ALIASES.get(alias, [head]):
        found = shutil.which(exe)
        if found:
            return [found, *parts[1:]]
    if os.name == "nt":
        found = _windows_browser_exe(alias)
        if found:
            return [found, *parts[1:]]
    if sys.platform == "darwin" and alias in BROWSER_ALIASES:
        app = {"chrome": "Google Chrome", "edge": "Microsoft Edge", "brave": "Brave Browser"}.get(alias, alias.title())
        return ["open", "-a", app]
    raise LookupError(f"Browser {name!r} was not found. Use 'default' or a full path to the executable.")


def _spawn(cmd: list[str], cwd: str | None = None) -> None:
    """Start a process fully detached from KARM's console."""
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "cwd": cwd}
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        kwargs["creationflags"] = flags
        kwargs["close_fds"] = True
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)  # noqa: S603 - commands come from the user's own config


def _open_with_system(target: str) -> None:
    if os.name == "nt":
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        _spawn(["open", target])
    else:
        _spawn(["xdg-open", target])


def open_url(url: str, browser: str | None = None) -> None:
    cmd = resolve_browser(browser)
    if cmd is None:
        if not webbrowser.open_new_tab(url):
            raise RuntimeError("No web browser could be started.")
    else:
        _spawn([*cmd, url])


def open_path(target: str) -> None:
    path = Path(os.path.expandvars(target)).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"Path does not exist: {path}")
    _open_with_system(str(path))


def open_app(target: str, args: list[str]) -> None:
    expanded = os.path.expandvars(os.path.expanduser(target))
    exe = expanded if Path(expanded).is_file() else shutil.which(expanded)
    expanded_args = [os.path.expandvars(os.path.expanduser(a)) for a in args]
    if exe:
        _spawn([exe, *expanded_args])
        return
    if os.name == "nt" and not expanded_args:
        # Lets Windows resolve App Paths / registered apps (e.g. "winword").
        os.startfile(expanded)  # type: ignore[attr-defined]
        return
    if sys.platform == "darwin":
        _spawn(["open", "-a", expanded, *(["--args", *expanded_args] if expanded_args else [])])
        return
    raise FileNotFoundError(f"Application not found: {target}")


def open_item(item: Item, browser: str | None = None) -> None:
    if item.type == "url":
        open_url(item.target, browser)
    elif item.type == "path":
        open_path(item.target)
    elif item.type == "app":
        open_app(item.target, item.args)
    else:  # pragma: no cover - validated earlier
        raise ValueError(f"Unknown item type {item.type}")


def launch(
    items: list[Item],
    browser: str | None = None,
    delay: float = 0.0,
    dry_run: bool = False,
    on_result: Callable[[LaunchResult], None] | None = None,
    opener: Callable[[Item, str | None], None] = open_item,
) -> list[LaunchResult]:
    """Open every enabled item, continuing past failures, and report results."""
    results: list[LaunchResult] = []
    active = [i for i in items if i.enabled]
    for index, item in enumerate(active):
        if dry_run:
            result = LaunchResult(item, True, "dry run")
        else:
            try:
                opener(item, browser)
                result = LaunchResult(item, True)
            except Exception as exc:  # keep going; report at the end
                result = LaunchResult(item, False, str(exc) or exc.__class__.__name__)
        results.append(result)
        if on_result:
            on_result(result)
        if delay and not dry_run and index < len(active) - 1:
            time.sleep(delay)
    return results
