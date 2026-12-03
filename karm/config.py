"""Configuration model, validation, migration and persistence for KARM.

Config file format (version 2)::

    {
        "version": 2,
        "default_profile": "work",
        "profiles": {
            "work": {
                "description": "Daily work setup",
                "browser": null,
                "delay": 0.0,
                "items": [
                    {"type": "url",  "target": "https://github.com", "name": "GitHub"},
                    {"type": "app",  "target": "code", "args": ["C:/projects/api"]},
                    {"type": "path", "target": "C:/projects/api"}
                ]
            }
        }
    }

Version 1 files (``{"websites": [...]}``) produced by KARM 1.x are migrated
automatically into a ``default`` profile the first time they are loaded.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CONFIG_VERSION = 2
DEFAULT_PROFILE = "default"
ITEM_TYPES = ("url", "app", "path")
PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
MAX_DELAY = 60.0
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_EXECUTABLE_EXTENSIONS = {"exe", "bat", "cmd", "msc", "lnk", "ps1", "sh", "py", "jar", "appref-ms"}


class ConfigError(Exception):
    """Raised when a configuration file is missing, unreadable or invalid."""


# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
def default_config_path() -> Path:
    """Return the platform-appropriate default config location.

    Precedence: ``KARM_CONFIG`` env var > ``%APPDATA%`` (Windows) >
    ``$XDG_CONFIG_HOME`` > ``~/.config``.
    """
    env = os.environ.get("KARM_CONFIG")
    if env:
        return Path(env).expanduser()
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "KARM" / "config.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "KARM" / "config.json"


# --------------------------------------------------------------------------- #
# Validation helpers
# --------------------------------------------------------------------------- #
def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and " " not in url


def normalize_url(url: str) -> str:
    """Add ``https://`` when the user typed a bare domain like ``github.com``."""
    url = url.strip()
    if not url:
        return url
    if "://" not in url:
        candidate = "https://" + url
        host = urlparse(candidate).netloc
        if host and ("." in host or host.split(":")[0] == "localhost"):
            return candidate
    return url


def looks_like_url(target: str) -> bool:
    target = target.strip()
    if re.match(r"^https?://", target, re.IGNORECASE):
        return True
    # Windows drive letters ("C:\..."), absolute/relative paths and ~ are not URLs.
    if re.match(r"^[A-Za-z]:[\\/]", target) or target.startswith(("/", "\\", "~", ".")):
        return False
    first = re.split(r"[/?#]", target, maxsplit=1)[0]
    if first.rsplit(".", 1)[-1].lower() in _EXECUTABLE_EXTENSIONS:
        return False
    return bool(re.match(r"^(localhost|[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)(:\d+)?$", first))


def guess_item_type(target: str) -> str:
    """Infer whether a target is a URL, an existing path, or an application."""
    if looks_like_url(target):
        return "url"
    expanded = Path(os.path.expandvars(target)).expanduser()
    if expanded.exists() or re.match(r"^[A-Za-z]:[\\/]", target) or target.startswith(("/", "~", ".")):
        return "path"
    return "app"


def check_text(value: str, what: str) -> str:
    """Reject control characters (incl. ANSI escape sequences) in config text.

    Prevents an imported or hand-edited config from injecting terminal escape
    sequences into KARM's output or hidden characters into launched commands.
    """
    if _CONTROL_CHARS.search(value):
        raise ConfigError(f"{what} contains control characters, which are not allowed.")
    return value


def target_key(kind: str, target: str) -> tuple[str, str]:
    """Comparison key so equivalent targets count as duplicates.

    ``https://GitHub.com``, ``https://github.com/`` and ``github.com`` are the
    same website; paths and apps compare case-insensitively on Windows.
    """
    if kind == "url":
        parsed = urlparse(normalize_url(target))
        path = parsed.path.rstrip("/")
        rest = path + (f"?{parsed.query}" if parsed.query else "") + (f"#{parsed.fragment}" if parsed.fragment else "")
        return kind, f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{rest}"
    if kind == "path":
        target = target.replace("\\", "/").rstrip("/") or target
    return kind, target.lower() if os.name == "nt" else target


def validate_profile_name(name: str) -> str:
    if not isinstance(name, str) or not PROFILE_NAME_RE.match(name):
        raise ConfigError(
            f"Invalid profile name {name!r}. Use 1-64 letters, digits, '-', '_' or '.', "
            "starting with a letter or digit."
        )
    return name


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass
class Item:
    type: str
    target: str
    name: str = ""
    args: list[str] = field(default_factory=list)
    enabled: bool = True

    @classmethod
    def from_value(cls, value: Any, where: str = "item") -> Item:
        if isinstance(value, str):  # shorthand: a bare string is a URL/app/path
            target = value.strip()
            kind = guess_item_type(target)
            if kind == "url":
                target = normalize_url(target)
            value = {"type": kind, "target": target}
        if not isinstance(value, dict):
            raise ConfigError(f"{where}: must be a string or an object.")

        kind = value.get("type", "url")
        target = value.get("target", value.get("url"))
        if kind not in ITEM_TYPES:
            raise ConfigError(f"{where}: unknown type {kind!r} (expected one of {', '.join(ITEM_TYPES)}).")
        if not isinstance(target, str) or not target.strip():
            raise ConfigError(f"{where}: 'target' must be a non-empty string.")
        target = check_text(target.strip(), f"{where}: 'target'")
        if kind == "url" and not is_valid_url(target):
            raise ConfigError(f"{where}: invalid website URL {target!r}.")

        args = value.get("args", [])
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ConfigError(f"{where}: 'args' must be a list of strings.")
        for arg in args:
            check_text(arg, f"{where}: argument")
        name = value.get("name", "")
        if not isinstance(name, str):
            raise ConfigError(f"{where}: 'name' must be a string.")
        check_text(name, f"{where}: 'name'")
        enabled = value.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ConfigError(f"{where}: 'enabled' must be true or false.")
        return cls(type=kind, target=target, name=name.strip(), args=list(args), enabled=enabled)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.type, "target": self.target}
        if self.name:
            data["name"] = self.name
        if self.args:
            data["args"] = list(self.args)
        if not self.enabled:
            data["enabled"] = False
        return data

    @property
    def label(self) -> str:
        return self.name or self.target


@dataclass
class Profile:
    items: list[Item] = field(default_factory=list)
    description: str = ""
    browser: str | None = None
    delay: float = 0.0

    @classmethod
    def from_dict(cls, data: Any, name: str) -> Profile:
        where = f"profile '{name}'"
        if isinstance(data, list):  # shorthand: a profile can be just a list of items
            data = {"items": data}
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: must be an object.")
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise ConfigError(f"{where}: 'items' must be a list.")
        items = [Item.from_value(v, f"{where}, item {i + 1}") for i, v in enumerate(raw_items)]

        browser = data.get("browser")
        if browser is not None and (not isinstance(browser, str) or not browser.strip()):
            raise ConfigError(f"{where}: 'browser' must be a non-empty string or null.")
        if browser is not None:
            check_text(browser, f"{where}: 'browser'")
        delay = data.get("delay", 0.0)
        if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not 0 <= delay <= MAX_DELAY:
            raise ConfigError(f"{where}: 'delay' must be a number between 0 and {MAX_DELAY:g} seconds.")
        description = data.get("description", "")
        if not isinstance(description, str):
            raise ConfigError(f"{where}: 'description' must be a string.")
        check_text(description, f"{where}: 'description'")
        return cls(items=items, description=description, browser=browser, delay=float(delay))

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        if self.description:
            data["description"] = self.description
        data["browser"] = self.browser
        data["delay"] = self.delay
        data["items"] = [item.to_dict() for item in self.items]
        return data

    def contains(self, item: Item) -> bool:
        key = target_key(item.type, item.target)
        return any(target_key(i.type, i.target) == key for i in self.items)

    def find(self, ref: str) -> int:
        """Return the index of an item by 1-based number, name or target."""
        ref = ref.strip()
        if ref.isdigit():
            idx = int(ref) - 1
            if 0 <= idx < len(self.items):
                return idx
            raise ConfigError(f"No item #{ref}. This profile has {len(self.items)} item(s).")
        lowered = ref.lower()
        for idx, item in enumerate(self.items):
            if item.name.lower() == lowered or item.target.lower() == lowered:
                return idx
        for idx, item in enumerate(self.items):
            if item.type == "url" and looks_like_url(ref) and target_key("url", ref) == target_key("url", item.target):
                return idx
            if item.type != "url" and target_key(item.type, ref) == target_key(item.type, item.target):
                return idx
        raise ConfigError(f"No item matching {ref!r}.")


@dataclass
class Config:
    profiles: dict[str, Profile] = field(default_factory=dict)
    default_profile: str = DEFAULT_PROFILE

    # -- construction ------------------------------------------------------ #
    @classmethod
    def from_dict(cls, data: Any) -> Config:
        if not isinstance(data, dict):
            raise ConfigError("Configuration must be a JSON object.")
        data = migrate(data)
        raw_profiles = data.get("profiles")
        if not isinstance(raw_profiles, dict):
            raise ConfigError("'profiles' must be an object mapping names to profiles.")
        profiles: dict[str, Profile] = {}
        for name, raw in raw_profiles.items():
            validate_profile_name(name)
            profiles[name] = Profile.from_dict(raw, name)
        default = data.get("default_profile") or (next(iter(profiles)) if profiles else DEFAULT_PROFILE)
        if profiles and default not in profiles:
            raise ConfigError(f"default_profile {default!r} does not exist.")
        return cls(profiles=profiles, default_profile=default)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": CONFIG_VERSION,
            "default_profile": self.default_profile,
            "profiles": {name: p.to_dict() for name, p in self.profiles.items()},
        }

    # -- profile helpers --------------------------------------------------- #
    def get(self, name: str | None = None) -> Profile:
        name = name or self.default_profile
        if name not in self.profiles:
            available = ", ".join(self.profiles) or "none"
            raise ConfigError(f"Profile {name!r} not found. Available profiles: {available}.")
        return self.profiles[name]

    def ensure(self, name: str | None = None) -> Profile:
        name = validate_profile_name(name or self.default_profile)
        if name not in self.profiles:
            self.profiles[name] = Profile()
            if len(self.profiles) == 1:
                self.default_profile = name
        return self.profiles[name]


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Upgrade older config formats to the current version (non-destructive)."""
    data = copy.deepcopy(data)
    version = data.get("version", 1 if "websites" in data else CONFIG_VERSION)
    if not isinstance(version, int):
        raise ConfigError("'version' must be an integer.")
    if version > CONFIG_VERSION:
        raise ConfigError(
            f"This config was written by a newer KARM (format v{version}). Please update KARM."
        )
    if version < 2 and "profiles" not in data:
        websites = data.get("websites", [])
        if not isinstance(websites, list):
            raise ConfigError("'websites' must be a list.")
        data = {
            "version": CONFIG_VERSION,
            "default_profile": DEFAULT_PROFILE,
            "profiles": {DEFAULT_PROFILE: {"items": [{"type": "url", "target": u} for u in websites]}},
        }
    return data


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def load(path: Path) -> Config:
    if not path.exists():
        raise ConfigError(f"No configuration found at {path}.")
    try:
        with path.open("r", encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}") from exc
    except OSError as exc:
        raise ConfigError(f"Could not read {path}: {exc}") from exc
    return Config.from_dict(raw)


def save(config: Config, path: Path, backup: bool = True) -> None:
    """Write the config atomically, keeping the previous version as ``.bak``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(config.to_dict(), indent=4, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        if backup and path.exists():
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
