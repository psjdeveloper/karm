"""Command-line interface for KARM."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from karm import __version__, ui
from karm.config import (
    DEFAULT_PROFILE,
    ITEM_TYPES,
    MAX_DELAY,
    Config,
    ConfigError,
    Item,
    Profile,
    check_text,
    default_config_path,
    guess_item_type,
    is_valid_url,
    load,
    normalize_url,
    save,
    validate_profile_name,
)
from karm.launcher import LaunchResult, launch, resolve_browser

COMMANDS = (
    "open", "setup", "add", "remove", "rm", "enable", "disable", "move", "list", "ls",
    "profile", "profiles", "export", "import", "edit", "path", "doctor", "version",
)

EXAMPLES = """\
examples:
  karm                         open your default profile
  karm work                    open the "work" profile (shortcut for: karm open work)
  karm open work study         open several profiles at once
  karm open --dry-run          show what would be opened
  karm add github.com          add a website (https:// is added for you)
  karm add code --arg C:\\dev   add an application with arguments
  karm add C:\\projects -p work add a folder to the "work" profile
  karm list --all              show every profile and item
  karm profile create study    create a new profile
  karm export backup.json      back up your configuration
"""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
class Context:
    """Loads and saves the config, guarding against lost concurrent updates.

    The file's fingerprint is recorded when it is loaded; if another KARM
    process changes the file before we save, the save is refused instead of
    silently overwriting the other change.
    """

    def __init__(self, config_path: Path):
        self.path = config_path
        self._fingerprint: bytes | None = None
        self._loaded = False

    def _read_fingerprint(self) -> bytes | None:
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ConfigError(f"Could not read {self.path}: {exc}") from exc

    def load(self) -> Config:
        self._fingerprint = self._read_fingerprint()
        self._loaded = True
        return load(self.path)

    def load_or_new(self) -> Config:
        if self.path.exists():
            return self.load()
        self._fingerprint = None
        self._loaded = True
        return Config()

    def save(self, config: Config) -> None:
        if self._loaded and self._read_fingerprint() != self._fingerprint:
            raise ConfigError(
                f"{self.path} was changed by another program while KARM was running. "
                "Nothing was saved - please run the command again."
            )
        save(config, self.path)
        self._fingerprint = self._read_fingerprint()


def _parse_delay(value: str) -> float:
    try:
        delay = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("delay must be a number") from None
    if not 0 <= delay <= MAX_DELAY:
        raise argparse.ArgumentTypeError(f"delay must be between 0 and {MAX_DELAY:g} seconds")
    return delay


def _build_item(target: str, kind: str | None, name: str = "", args: list[str] | None = None) -> Item:
    target = check_text(target.strip(), "Target")
    if not target:
        raise ConfigError("Target cannot be empty.")
    check_text(name, "Name")
    for arg in args or []:
        check_text(arg, "Argument")
    kind = kind or guess_item_type(target)
    if kind == "url":
        target = normalize_url(target)
        if not is_valid_url(target):
            raise ConfigError(f"{target!r} is not a valid http(s) URL.")
    return Item(type=kind, target=target, name=name, args=list(args or []))


def _describe(item: Item) -> str:
    kind = ui.paint(f"{item.type:<4}", {"url": "blue", "app": "magenta", "path": "yellow"}[item.type])
    text = ui.clean(item.target)
    if item.args:
        text += " " + " ".join(shlex.quote(ui.clean(a)) for a in item.args)
    if item.name:
        text = f"{ui.paint(ui.clean(item.name), 'bold')}  {ui.paint(text, 'dim')}"
    if not item.enabled:
        text += ui.paint("  (disabled)", "dim")
    return f"{kind}  {text}"


def _print_profile(name: str, profile: Profile, is_default: bool) -> None:
    marker = ui.paint(" (default)", "green") if is_default else ""
    ui.heading(f"{name}{marker}")
    meta = []
    if profile.description:
        meta.append(ui.clean(profile.description))
    if profile.browser:
        meta.append(f"browser: {ui.clean(profile.browser)}")
    if profile.delay:
        meta.append(f"delay: {profile.delay:g}s")
    if meta:
        ui.info(ui.paint("  " + " | ".join(meta), "dim"))
    if not profile.items:
        ui.info(ui.paint("  (no items yet - add one with: karm add <target> -p " + name + ")", "dim"))
    for idx, item in enumerate(profile.items, 1):
        ui.info(f"  {idx:>2}. {_describe(item)}")


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def cmd_open(ctx: Context, args: argparse.Namespace) -> int:
    if not ctx.path.exists():
        ui.info(ui.paint("\nWelcome to KARM!", "bold") + " Let's set up your workspace for the first time.")
        rc = run_setup(ctx, DEFAULT_PROFILE)
        if rc != 0 or not ctx.path.exists():
            return rc
        if not ui.confirm("\nOpen your workspace now?", default=True):
            return 0

    config = ctx.load()
    names = args.profiles or [config.default_profile]
    plan: list[tuple[str, Profile]] = [(n, config.get(n)) for n in names]

    failures = 0
    total = 0
    for name, profile in plan:
        items = profile.items
        if args.type:
            items = [i for i in items if i.type in args.type]
        if not any(i.enabled for i in items):
            ui.warn(f"Profile '{name}' has nothing to open. Add items with: karm add <target> -p {name}")
            continue

        browser = args.browser if args.browser is not None else profile.browser
        delay = args.delay if args.delay is not None else profile.delay
        if browser and not args.dry_run:
            try:
                resolve_browser(browser)
            except LookupError as exc:
                ui.warn(f"{exc} Falling back to the system default browser.")
                browser = None

        title = "Dry run for" if args.dry_run else "Opening"
        ui.heading(f"\n{title} '{name}'...")

        def report(result: LaunchResult) -> None:
            if result.ok:
                ui.info(f"  {ui.paint('->', 'green')} {_describe(result.item)}")
            else:
                ui.error(f"{result.item.label}: {result.message}")

        results = launch(items, browser=browser, delay=delay, dry_run=args.dry_run, on_result=report)
        total += len(results)
        failures += sum(1 for r in results if not r.ok)

    if total == 0:
        return 1
    if failures:
        ui.warn(f"\n{total - failures}/{total} item(s) opened; {failures} failed.")
        return 2
    if not args.dry_run:
        ui.success(f"\nYour workspace is ready! ({total} item{'s' if total != 1 else ''} opened)")
    return 0


def run_setup(ctx: Context, profile_name: str | None) -> int:
    config = ctx.load_or_new()
    name = validate_profile_name(profile_name or (config.default_profile if config.profiles else DEFAULT_PROFILE))
    existing = config.profiles.get(name)

    ui.heading(f"\nKARM Setup - profile '{name}'")
    ui.info("Add the websites, apps, folders or files you use every day.")
    ui.info(ui.paint("Examples: github.com  |  https://mail.google.com  |  code  |  C:\\Projects", "dim"))

    items: list[Item] = []
    if existing and existing.items:
        ui.info(f"\nThis profile already has {len(existing.items)} item(s):")
        for idx, item in enumerate(existing.items, 1):
            ui.info(f"  {idx:>2}. {_describe(item)}")
        if ui.confirm("Keep them and add more?", default=True):
            items = list(existing.items)

    ui.info("")
    while True:
        raw = ui.ask("Add item (blank to finish)")
        if not raw:
            break
        try:
            item = _build_item(raw, None)
        except ConfigError as exc:
            ui.error(str(exc))
            continue
        if Profile(items=items).contains(item):
            ui.warn("Already in this profile - skipped.")
            continue
        items.append(item)
        ui.success(f"Added {item.type}: {item.target}")

    if not items:
        ui.warn("No items added. Configuration not saved.")
        return 1

    profile = existing or Profile()
    profile.items = items
    config.profiles[name] = profile
    if len(config.profiles) == 1 or config.default_profile not in config.profiles:
        config.default_profile = name
    ctx.save(config)
    ui.success(f"Saved {len(items)} item(s) to profile '{name}' ({ctx.path}).")
    return 0


def cmd_setup(ctx: Context, args: argparse.Namespace) -> int:
    return run_setup(ctx, args.profile)


def cmd_add(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load_or_new()
    profile = config.ensure(args.profile)
    name = args.profile or config.default_profile
    item = _build_item(args.target, args.type, args.name or "", args.arg)
    if not args.allow_duplicate and profile.contains(item):
        ui.warn(f"{item.target} is already in '{name}'. Use --allow-duplicate to add it anyway.")
        return 1
    if args.position:
        profile.items.insert(max(0, min(args.position - 1, len(profile.items))), item)
    else:
        profile.items.append(item)
    ctx.save(config)
    ui.success(f"Added {item.type} '{item.label}' to profile '{name}'.")
    return 0


def cmd_remove(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load()
    name = args.profile or config.default_profile
    profile = config.get(name)
    removed = profile.items.pop(profile.find(args.item))
    ctx.save(config)
    ui.success(f"Removed '{removed.label}' from profile '{name}'.")
    return 0


def cmd_toggle(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load()
    name = args.profile or config.default_profile
    profile = config.get(name)
    item = profile.items[profile.find(args.item)]
    item.enabled = args.command == "enable"
    ctx.save(config)
    ui.success(f"{'Enabled' if item.enabled else 'Disabled'} '{item.label}' in profile '{name}'.")
    return 0


def cmd_move(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load()
    name = args.profile or config.default_profile
    profile = config.get(name)
    item = profile.items.pop(profile.find(args.item))
    position = max(1, min(args.position, len(profile.items) + 1))
    profile.items.insert(position - 1, item)
    ctx.save(config)
    ui.success(f"Moved '{item.label}' to position {position} in '{name}'.")
    return 0


def cmd_list(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load()
    names = list(config.profiles) if args.all else [args.profile or config.default_profile]
    if args.json:
        data = {n: config.get(n).to_dict() for n in names}
        print(json.dumps(data if args.all else data[names[0]], indent=2, ensure_ascii=False))
        return 0
    for i, name in enumerate(names):
        if i:
            ui.info("")
        _print_profile(name, config.get(name), name == config.default_profile)
    return 0


def cmd_profile(ctx: Context, args: argparse.Namespace) -> int:
    action = args.action or "list"
    if action == "list":
        config = ctx.load()
        for name, profile in config.profiles.items():
            star = ui.paint("*", "green") if name == config.default_profile else " "
            desc = ui.paint(f"  {profile.description}", "dim") if profile.description else ""
            ui.info(f"{star} {name:<20} {len(profile.items):>3} item(s){desc}")
        return 0

    config = ctx.load_or_new()
    if action == "create":
        name = validate_profile_name(args.name)
        if name in config.profiles:
            raise ConfigError(f"Profile '{name}' already exists.")
        source = config.get(args.copy_from) if args.copy_from else None
        profile = Profile.from_dict(source.to_dict(), name) if source else Profile()
        if args.description is not None:
            profile.description = args.description
        config.profiles[name] = profile
        if len(config.profiles) == 1:
            config.default_profile = name
        ctx.save(config)
        ui.success(f"Created profile '{name}'.")
    elif action == "delete":
        config.get(args.name)
        if not args.yes and not ui.confirm(f"Delete profile '{args.name}' and all its items?"):
            ui.info("Cancelled.")
            return 1
        del config.profiles[args.name]
        if config.default_profile == args.name:
            config.default_profile = next(iter(config.profiles), DEFAULT_PROFILE)
        ctx.save(config)
        ui.success(f"Deleted profile '{args.name}'.")
    elif action == "rename":
        config.get(args.name)
        new = validate_profile_name(args.new_name)
        if new in config.profiles:
            raise ConfigError(f"Profile '{new}' already exists.")
        config.profiles = {(new if k == args.name else k): v for k, v in config.profiles.items()}
        if config.default_profile == args.name:
            config.default_profile = new
        ctx.save(config)
        ui.success(f"Renamed '{args.name}' to '{new}'.")
    elif action == "default":
        config.get(args.name)
        config.default_profile = args.name
        ctx.save(config)
        ui.success(f"'{args.name}' is now the default profile.")
    elif action == "set":
        profile = config.get(args.name)
        if args.browser is not None:
            if args.browser.lower() not in ("default", "system", ""):
                resolve_browser(args.browser)  # validate early
                profile.browser = args.browser
            else:
                profile.browser = None
        if args.delay is not None:
            profile.delay = args.delay
        if args.description is not None:
            profile.description = args.description
        ctx.save(config)
        ui.success(f"Updated profile '{args.name}'.")
    return 0


def cmd_export(ctx: Context, args: argparse.Namespace) -> int:
    config = ctx.load()
    if args.profile:
        subset = Config(profiles={args.profile: config.get(args.profile)}, default_profile=args.profile)
        data = subset.to_dict()
    else:
        data = config.to_dict()
    text = json.dumps(data, indent=4, ensure_ascii=False) + "\n"
    if not args.file or args.file == "-":
        sys.stdout.write(text)
        return 0
    out = Path(args.file).expanduser()
    if _same_file(out, ctx.path) or _same_file(out, ctx.path.with_name(ctx.path.name + ".bak")):
        raise ConfigError("Refusing to export over KARM's own configuration or its backup. Choose another file.")
    if out.exists() and not args.force:
        raise ConfigError(f"{out} already exists. Use --force to overwrite.")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, out)
    ui.success(f"Exported to {out}.")
    return 0


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def cmd_import(ctx: Context, args: argparse.Namespace) -> int:
    source = Path(args.file).expanduser()
    if _same_file(source, ctx.path):
        raise ConfigError("That file is already your active configuration.")
    incoming = load(source)
    apps = [(n, i) for n, p in incoming.profiles.items() for i in p.items if i.type == "app"]
    if apps:
        # Imported apps run programs on this computer when a profile is opened: show them first.
        ui.warn(f"This file contains {len(apps)} application item(s) that will run programs when opened:")
        for name, item in apps:
            line = ui.clean(item.target) + "".join(" " + shlex.quote(ui.clean(a)) for a in item.args)
            ui.info(f"    [{name}] {line}")
        if not args.yes and not ui.confirm("Import them?", default=False):
            ui.info("Cancelled. Nothing was imported.")
            return 1
    if args.replace or not ctx.path.exists():
        config = incoming
    else:
        config = ctx.load()
        for name, profile in incoming.profiles.items():
            if name in config.profiles:
                if args.skip_existing:
                    ui.warn(f"Skipped existing profile '{name}'.")
                    continue
                current = config.profiles[name]
                for item in profile.items:
                    if not current.contains(item):
                        current.items.append(item)
            else:
                config.profiles[name] = profile
    ctx.save(config)
    ui.success(f"Imported {len(incoming.profiles)} profile(s) from {source}.")
    return 0


def cmd_edit(ctx: Context, args: argparse.Namespace) -> int:
    if not ctx.path.exists():
        ctx.save(Config(profiles={DEFAULT_PROFILE: Profile()}))
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if editor:
        cmd = [*shlex.split(editor, posix=os.name != "nt"), str(ctx.path)]
    elif os.name == "nt":
        cmd = ["notepad.exe", str(ctx.path)]
    elif sys.platform == "darwin":
        cmd = ["open", "-W", "-t", str(ctx.path)]
    else:
        cmd = [shutil.which("nano") or shutil.which("vi") or "vi", str(ctx.path)]
    # Resolve .cmd/.bat launchers (e.g. VS Code's "code") which Windows can't run by bare name.
    cmd[0] = shutil.which(cmd[0]) or cmd[0]
    ui.info(f"Opening {ctx.path} ...")
    if os.path.basename(cmd[0]).lower().startswith("code"):
        ui.info(ui.paint("Tip: set EDITOR=\"code --wait\" so KARM can validate after you close the file.", "dim"))
    try:
        # The editor comes from the user's own EDITOR/VISUAL variable and runs without a shell.
        subprocess.call(cmd)  # noqa: S603  # nosec B603
    except OSError as exc:
        raise ConfigError(f"Could not start editor {cmd[0]!r}: {exc}") from exc
    try:
        ctx.load()
        ui.success("Configuration is valid.")
        return 0
    except ConfigError as exc:
        ui.error(f"Your edited configuration has a problem: {exc}")
        ui.info(f"The previous version is kept at {ctx.path}.bak")
        return 1


def cmd_path(ctx: Context, args: argparse.Namespace) -> int:
    print(ctx.path)
    return 0


def cmd_doctor(ctx: Context, args: argparse.Namespace) -> int:
    problems = 0
    ui.heading("KARM doctor")
    ui.info(f"  version      {__version__}")
    ui.info(f"  python       {platform.python_version()} ({sys.executable if not getattr(sys, 'frozen', False) else 'bundled'})")
    ui.info(f"  platform     {platform.system()} {platform.release()}")
    ui.info(f"  config       {ctx.path}")
    if not ctx.path.exists():
        ui.warn("No configuration yet. Run: karm setup")
        return 1
    try:
        config = ctx.load()
    except ConfigError as exc:
        ui.error(str(exc))
        return 1
    ui.success(f"Configuration is valid ({len(config.profiles)} profile(s)).")
    for name, profile in config.profiles.items():
        if profile.browser:
            try:
                resolve_browser(profile.browser)
            except LookupError as exc:
                problems += 1
                ui.warn(f"[{name}] {exc}")
        if not profile.items:
            ui.warn(f"[{name}] profile is empty.")
        for idx, item in enumerate(profile.items, 1):
            if item.type == "path":
                if not Path(os.path.expandvars(item.target)).expanduser().exists():
                    problems += 1
                    ui.warn(f"[{name}] #{idx} path not found: {item.target}")
            elif item.type == "app":
                target = os.path.expandvars(os.path.expanduser(item.target))
                if not (Path(target).is_file() or shutil.which(target)):
                    if os.name == "nt":
                        note = f"  [{name}] #{idx} '{item.target}' is not on PATH; Windows may still resolve it."
                        ui.info(ui.paint(note, "dim"))
                    else:
                        problems += 1
                        ui.warn(f"[{name}] #{idx} application not found: {item.target}")
    if problems:
        ui.warn(f"{problems} problem(s) found.")
        return 1
    ui.success("Everything looks good!")
    return 0


def cmd_version(ctx: Context, args: argparse.Namespace) -> int:
    print(f"karm {__version__}")
    return 0


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="karm",
        description="KARM: Set it once. Get to work. Open your whole workspace with one command.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"karm {__version__}")
    parser.add_argument("-c", "--config", help="path to a custom configuration file (or set KARM_CONFIG)")
    parser.add_argument("-q", "--quiet", action="store_true", help="only print warnings and errors")
    parser.add_argument("--no-color", action="store_true", help="disable colored output")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p = sub.add_parser("open", help="open one or more profiles (default command)")
    p.add_argument("profiles", nargs="*", help="profile names (default: the default profile)")
    p.add_argument("-n", "--dry-run", action="store_true", help="show what would be opened without opening it")
    p.add_argument("-b", "--browser", help="override the browser: chrome, edge, firefox, brave, default or a path")
    p.add_argument("-d", "--delay", type=_parse_delay, help="seconds to wait between items")
    p.add_argument("-t", "--type", action="append", choices=ITEM_TYPES, help="only open items of this type (repeatable)")
    p.set_defaults(func=cmd_open)

    p = sub.add_parser("setup", help="interactively configure a profile")
    p.add_argument("profile", nargs="?", help="profile to configure (default: the default profile)")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("add", help="add a website, app, folder or file")
    p.add_argument("target", help="URL, application name/path, or folder/file path")
    p.add_argument("-p", "--profile", help="profile to add to (created if missing)")
    p.add_argument("-t", "--type", choices=ITEM_TYPES, help="item type (auto-detected by default)")
    p.add_argument("-n", "--name", help="friendly display name")
    p.add_argument("-a", "--arg", action="append", default=[], help="argument passed to an app (repeatable)")
    p.add_argument("--position", type=int, help="insert at this 1-based position")
    p.add_argument("--allow-duplicate", action="store_true", help="add even if the target already exists")
    p.set_defaults(func=cmd_add)

    for name, aliases, help_text in (("remove", ["rm"], "remove an item"),):
        p = sub.add_parser(name, aliases=aliases, help=help_text)
        p.add_argument("item", help="item number (see 'karm list'), name or target")
        p.add_argument("-p", "--profile", help="profile (default: the default profile)")
        p.set_defaults(func=cmd_remove)

    for name in ("enable", "disable"):
        p = sub.add_parser(name, help=f"{name} an item without deleting it")
        p.add_argument("item", help="item number, name or target")
        p.add_argument("-p", "--profile", help="profile (default: the default profile)")
        p.set_defaults(func=cmd_toggle)

    p = sub.add_parser("move", help="reorder an item")
    p.add_argument("item", help="item number, name or target")
    p.add_argument("position", type=int, help="new 1-based position")
    p.add_argument("-p", "--profile", help="profile (default: the default profile)")
    p.set_defaults(func=cmd_move)

    p = sub.add_parser("list", aliases=["ls"], help="show the items in a profile")
    p.add_argument("-p", "--profile", help="profile to show (default: the default profile)")
    p.add_argument("-a", "--all", action="store_true", help="show every profile")
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("profile", aliases=["profiles"], help="manage profiles")
    psub = p.add_subparsers(dest="action", metavar="<action>")
    psub.add_parser("list", help="list profiles")
    q = psub.add_parser("create", help="create a profile")
    q.add_argument("name")
    q.add_argument("--from", dest="copy_from", help="copy items and settings from another profile")
    q.add_argument("--description")
    q = psub.add_parser("delete", help="delete a profile")
    q.add_argument("name")
    q.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    q = psub.add_parser("rename", help="rename a profile")
    q.add_argument("name")
    q.add_argument("new_name")
    q = psub.add_parser("default", help="set the default profile")
    q.add_argument("name")
    q = psub.add_parser("set", help="change profile settings")
    q.add_argument("name")
    q.add_argument("--browser", help="browser for this profile (use 'default' to reset)")
    q.add_argument("--delay", type=_parse_delay, help="seconds to wait between items")
    q.add_argument("--description")
    p.set_defaults(func=cmd_profile)

    p = sub.add_parser("export", help="export configuration as JSON")
    p.add_argument("file", nargs="?", help="output file (default: print to stdout)")
    p.add_argument("-p", "--profile", help="export only this profile")
    p.add_argument("-f", "--force", action="store_true", help="overwrite an existing file")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("import", help="import profiles from a JSON file")
    p.add_argument("file")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--replace", action="store_true", help="replace the whole configuration")
    mode.add_argument("--skip-existing", action="store_true", help="do not touch profiles that already exist")
    p.add_argument("-y", "--yes", action="store_true", help="import application items without asking")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("edit", help="open the config file in your editor")
    p.set_defaults(func=cmd_edit)
    p = sub.add_parser("path", help="print the config file location")
    p.set_defaults(func=cmd_path)
    p = sub.add_parser("doctor", help="check your configuration and environment")
    p.set_defaults(func=cmd_doctor)
    p = sub.add_parser("version", help="print the KARM version")
    p.set_defaults(func=cmd_version)
    return parser


def _rewrite_argv(argv: list[str]) -> list[str]:
    """Support ``karm`` (no command) and ``karm <profile>`` shortcuts."""
    options_with_value = {"-c", "--config"}
    global_flags = {"-q", "--quiet", "--no-color"}
    # Global flags may be written anywhere (e.g. `karm work --quiet`): hoist them.
    hoisted = [t for t in argv if t in global_flags]
    argv = hoisted + [t for t in argv if t not in global_flags]
    i = 0
    while i < len(argv):
        token = argv[i]
        if token in options_with_value:
            i += 2
            continue
        if token.startswith(("--config=", "-c=")) or token in global_flags:
            i += 1
            continue
        if token in ("-h", "--help", "-V", "--version") or token in COMMANDS:
            return argv
        # A profile name or an `open` option: treat as `karm open ...`.
        return argv[:i] + ["open"] + argv[i:]
    return argv + ["open"]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(_rewrite_argv(argv))
    if args.no_color:
        ui.set_colors(False)
    ui.set_quiet(args.quiet)
    config_path = Path(args.config).expanduser() if args.config else default_config_path()
    ctx = Context(config_path)
    if args.command in ("profile", "profiles") and not getattr(args, "action", None):
        args.action = "list"
    try:
        return args.func(ctx, args)
    except ConfigError as exc:
        ui.error(str(exc))
        return 1
    except LookupError as exc:
        ui.error(str(exc).strip("'\""))
        return 1
    except KeyboardInterrupt:
        ui.info("\nCancelled.")
        return 130
