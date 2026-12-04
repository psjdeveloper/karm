# Changelog

All notable changes to KARM are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [2.0.0] - 2026-12-03

A ground-up rewrite that turns KARM from a single script into a tested,
cross-platform workspace launcher.

### Added
- **Profiles** - keep separate workspaces (`work`, `study`, `streaming`...) and
  open them with `karm <profile>` or several at once with `karm open work study`.
- **Apps, folders and files** - items can now be websites, applications (with
  arguments) or paths, not just URLs. Types are auto-detected.
- **Smart URLs** - type `github.com`; KARM adds `https://` for you.
- New commands: `add`, `remove`/`rm`, `enable`, `disable`, `move`, `list`/`ls`,
  `profile` (create, delete, rename, default, set), `export`, `import`, `edit`,
  `path`, `doctor`, `version`.
- `open` options: `--dry-run`, `--browser`, `--delay`, `--type`.
- Per-profile browser (`chrome`, `edge`, `firefox`, `brave`, `opera`,
  `vivaldi`, a custom path, or the system default) and delay between items.
- `KARM_CONFIG` environment variable, `--quiet`, `--no-color`, `NO_COLOR` support.
- Colored output with automatic fallback on consoles without ANSI/Unicode.
- Meaningful exit codes: `0` success, `1` error, `2` some items failed, `130` cancelled.
- `uninstall.ps1` that cleans the install folder and the user PATH.
- Installer: SHA-256 verification, `-Version` pinning, `Unblock-File`.
- Test suite (pytest), GitHub Actions CI on Windows/macOS/Linux and an automated
  release workflow that builds `karm.exe` and publishes its checksum.
- `pyproject.toml` - install from source with `pip install .`.

### Changed
- Requires Python 3.10 or newer (3.9 reached end-of-life in October 2025).
- Configuration format v2. **Existing v1 configs (`{"websites": [...]}`) are
  migrated automatically** into a `default` profile - nothing to do.
- Config writes are atomic and the previous version is kept as `config.json.bak`.
- One failing item no longer stops the rest of the workspace from opening.
- Linux/macOS now use `$XDG_CONFIG_HOME/KARM/config.json` (`~/.config/KARM`).
- PyInstaller build no longer uses UPX (fewer antivirus false positives).

### Security
- Config text (names, targets, arguments, descriptions, browsers) may not contain control
  characters, and output is sanitized, so a shared config cannot inject terminal escape sequences.
- `karm import` lists every application item and asks before importing it (`--yes` to skip).
- Saves are refused if another program changed the config meanwhile, so updates are never lost.
- `karm export` refuses to overwrite the active config or its backup; exports are written atomically.
- Installer stops when the checksum can't be downloaded for any reason other than "not published",
  and rejects malformed checksum files.
- Release workflow: the tag is passed as data (no script injection), building runs with a
  read-only token, and only a separate publish job (which runs no project code) can write.

### Fixed
- Equivalent URLs (`github.com`, `https://GitHub.com/`) are now detected as duplicates.
- The installer no longer closes the PowerShell window on failure when run via `irm | iex`.
- JSON files saved with a UTF-8 BOM (e.g. by Notepad) now load correctly.
- Build artifacts (`build/`, `dist/`) are no longer committed to the repository.

## [1.0.0]

- Initial release: open a list of saved websites with `karm`; configure with `karm setup`.
