# KARM

### Set it once. Get to work.

[![CI](https://github.com/psjdeveloper/karm/actions/workflows/ci.yml/badge.svg)](https://github.com/psjdeveloper/karm/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

KARM is a fast, lightweight command-line **workspace launcher**. Save the
websites, apps, folders and files you open every day, group them into
**profiles**, and launch your entire setup with one command.

```text
> karm work

Opening 'work'...
  -> url   Gmail     https://mail.google.com
  -> url   GitHub    https://github.com/notifications
  -> app   VS Code   code C:\Users\you\Projects\api
  -> path  C:\Users\you\Projects\api

✔ Your workspace is ready! (4 items opened)
```

## Features

- **One command** - `karm` opens your default workspace.
- **Profiles** - separate setups for work, study, side-projects... `karm study`.
- **More than websites** - open applications (with arguments), folders and files.
- **Smart input** - type `github.com`; KARM adds `https://` and detects the item type.
- **Choose your browser** - per profile or per launch: Chrome, Edge, Firefox, Brave, Opera, Vivaldi or any path.
- **Dry run** - preview exactly what will open with `--dry-run`.
- **Enable / disable / reorder** items without deleting them.
- **Import / export** - back up your setup or share a profile with your team.
- **`karm doctor`** - finds broken paths, missing apps and unknown browsers.
- **Safe config** - validated, written atomically, previous version kept as a backup.
- **Private & offline** - no account, no telemetry, everything stays on your computer.
- **Zero dependencies** - pure Python standard library; a single `karm.exe` on Windows.

## Installation

### Windows (recommended)

Open PowerShell and run:

```powershell
irm https://raw.githubusercontent.com/psjdeveloper/karm/main/install.ps1 | iex
```

The installer downloads the latest `karm.exe` from GitHub Releases, verifies its
SHA-256 checksum, installs it to `%LOCALAPPDATA%\Programs\KARM` and adds it to
your user PATH. No administrator rights needed.

Install a specific version:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/psjdeveloper/karm/main/install.ps1))) -Version v2.0.0
```

### Any platform (from source)

Requires Python 3.10+.

```bash
pip install git+https://github.com/psjdeveloper/karm
karm --version
```

## Quick start

```powershell
karm setup                     # interactive setup of your default profile
karm                           # open it
```

Or build a workspace straight from the command line:

```powershell
karm add mail.google.com -n Gmail
karm add github.com/notifications -n GitHub
karm add code --arg C:\Projects\api -n "VS Code"
karm add C:\Projects\api
karm list
karm
```

## Commands

| Command | What it does |
| --- | --- |
| `karm` | Open the default profile |
| `karm <profile>` | Open a profile by name (shortcut for `karm open <profile>`) |
| `karm open [profiles...]` | Open one or more profiles |
| `karm setup [profile]` | Interactive setup |
| `karm add <target>` | Add a website, app, folder or file |
| `karm remove <item>` / `rm` | Remove an item (by number, name or target) |
| `karm enable <item>` / `disable <item>` | Toggle an item without deleting it |
| `karm move <item> <position>` | Reorder an item |
| `karm list` / `ls` | Show a profile (`--all` for every profile, `--json` for scripts) |
| `karm profile ...` | Manage profiles (see below) |
| `karm export [file]` | Export config as JSON (stdout if no file) |
| `karm import <file>` | Merge profiles from a file (`--replace`, `--skip-existing`) |
| `karm edit` | Open the config in your editor and validate it afterwards |
| `karm path` | Print the config file location |
| `karm doctor` | Check config, paths, apps and browsers |
| `karm --version` | Show the version |

Run `karm <command> --help` for every option.

### Opening options

```powershell
karm open --dry-run            # show what would open
karm open -b firefox           # use a specific browser this time
karm open -d 1.5               # wait 1.5 s between items (helps slow machines)
karm open -t url               # only websites (repeat -t for more types)
karm open work study           # several profiles at once
```

### Adding items

```powershell
karm add github.com                         # website (https:// added automatically)
karm add http://localhost:3000 -n "Dev server"
karm add notepad.exe                        # application on PATH
karm add "C:\Program Files\App\app.exe" -t app --arg --fullscreen
karm add C:\Projects\api -p work            # folder, into the "work" profile
karm add ~/Documents/notes.md               # file, opened with its default app
karm add github.com --position 1            # insert at the top
```

KARM detects the type automatically; force it with `-t url|app|path`.
Environment variables such as `%USERPROFILE%` or `$HOME` and `~` are expanded when opening.

### Profiles

```powershell
karm profile                                # list profiles (* = default)
karm profile create study --description "Uni stuff"
karm profile create work-remote --from work # copy an existing profile
karm profile default study                  # make it the default
karm profile set work --browser chrome --delay 0.5
karm profile set work --browser default     # back to the system browser
karm profile rename study learning
karm profile delete learning
```

`karm add` creates a profile automatically if it doesn't exist yet.

## Configuration

| Platform | Location |
| --- | --- |
| Windows | `%APPDATA%\KARM\config.json` |
| macOS / Linux | `$XDG_CONFIG_HOME/KARM/config.json` (default `~/.config/KARM/config.json`) |

Override with `-c path\to\config.json` or the `KARM_CONFIG` environment variable.
Every save keeps the previous version as `config.json.bak`.

```json
{
    "version": 2,
    "default_profile": "work",
    "profiles": {
        "work": {
            "description": "Daily development setup",
            "browser": "chrome",
            "delay": 0.3,
            "items": [
                { "type": "url",  "target": "https://mail.google.com", "name": "Gmail" },
                { "type": "app",  "target": "code", "args": ["%USERPROFILE%\\Projects\\api"] },
                { "type": "path", "target": "%USERPROFILE%\\Projects\\api" },
                { "type": "app",  "target": "slack", "enabled": false }
            ]
        }
    }
}
```

A full example lives in [`examples/config.example.json`](examples/config.example.json).
Items may also be written as plain strings (`"github.com"`) and KARM will work out the type.

**Upgrading from KARM 1.x?** Nothing to do - your old `{"websites": [...]}` file is
migrated into a `default` profile automatically the first time it is loaded.

### Environment variables

| Variable | Effect |
| --- | --- |
| `KARM_CONFIG` | Path to the config file |
| `NO_COLOR` / `KARM_NO_COLOR` | Disable colored output |
| `FORCE_COLOR` | Force colored output |
| `EDITOR` / `VISUAL` | Editor used by `karm edit` (Notepad on Windows by default) |
| `KARM_VERSION` | Version the installer downloads (default: latest) |

### Exit codes

`0` success · `1` error (bad config, unknown profile...) · `2` some items failed to open · `130` cancelled

## Tips

- **Start your day automatically:** press `Win + R`, type `shell:startup`, and create a
  shortcut there with the target `"%LOCALAPPDATA%\Programs\KARM\karm.exe" work`.
- **Desktop shortcut per profile:** create a shortcut to `karm.exe` and add the profile
  name as an argument, e.g. `...\KARM\karm.exe study`.
- **Share a setup with your team:** `karm export team.json -p work`, then teammates run
  `karm import team.json`. Only import files from people you trust: KARM lists any
  application items in the file and asks before importing them.

## Updating

Run the installation command again - it always fetches the latest release.

## Uninstalling

```powershell
irm https://raw.githubusercontent.com/psjdeveloper/karm/main/uninstall.ps1 | iex
```

This removes KARM and its PATH entry while keeping your configuration. To delete the
configuration as well:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/psjdeveloper/karm/main/uninstall.ps1))) -RemoveConfig
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, building `karm.exe` and the
release process. Changes are tracked in [CHANGELOG.md](CHANGELOG.md).

## Project

- **Repository:** https://github.com/psjdeveloper/karm
- **Releases:** https://github.com/psjdeveloper/karm/releases
- **Author:** Prasoon
- **Contributor:** Hanzla Baig (KARM 2.0)

---

*KARM - Set it once. Get to work.*
