# Contributing to KARM

Thanks for helping make KARM better!

## Development setup

```bash
git clone https://github.com/psjdeveloper/karm
cd karm
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Run KARM from source with `python -m karm` (or just `karm` after the editable install).
Use a throwaway config while developing so your real workspace is untouched:

```bash
# PowerShell
$env:KARM_CONFIG = "$env:TEMP\karm-dev.json"
# bash
export KARM_CONFIG=/tmp/karm-dev.json
```

## Checks

```bash
ruff check .        # lint
pytest              # tests
```

CI runs both on Windows and Linux for every push and pull request. macOS is tested
weekly and on demand (the "macOS" workflow), because hosted runners are often unavailable.

## Project layout

```
karm/
  cli.py        argument parsing and every command
  config.py     data model, validation, v1 -> v2 migration, atomic save
  launcher.py   opening URLs, apps and paths; browser resolution
  ui.py         colors, prompts and output helpers
automation.py   entry point used by PyInstaller
tests/          pytest suite
```

KARM deliberately has **no runtime dependencies** - please keep it that way.

## Building karm.exe

```bash
pip install pyinstaller
pyinstaller karm.spec --clean --noconfirm   # -> dist/karm.exe
```

## Releasing

1. Bump `__version__` in `karm/__init__.py` and add a `CHANGELOG.md` entry.
2. Commit, then tag and push: `git tag v2.0.1 && git push origin v2.0.1`.
3. The *Release* workflow builds `karm.exe`, generates `karm.exe.sha256` and
   publishes the GitHub Release. The installer picks it up automatically.

## Pull requests

- Keep changes focused and add tests for new behavior.
- Update the README and CHANGELOG when user-facing behavior changes.
