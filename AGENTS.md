<!-- SPDX-FileCopyrightText: 2026 Maxim Altoukhov <dev@maxalt.pro> -->
<!-- SPDX-License-Identifier: MIT -->

# Agent instructions

## Overview

A command-line script that downloads Microsoft's wallpapers from official URLs, verifies their checksums, and installs them on KDE Plasma or builds deb or rpm packages of them, one per group.

- `microsoft-wallpapers.py`: the whole program. Its header describes the wallpaper packages and the manifest format.
- `wallpapers.json`: the manifest, with the version, download URLs, groups, names and checksums.
- `screenshots/`: the README's wallpaper cards.

Never add the wallpapers to the repository: their redistribution terms are unclear, which is why the script downloads them. The small previews in `screenshots/` are the only exception.

## Checks

There is no build step and there are no automated tests. CI runs these checks:

```sh
python3 -m venv .venv
.venv/bin/pip install --requirement requirements-dev.txt

.venv/bin/ruff format --check
.venv/bin/ruff check
.venv/bin/mypy
.venv/bin/reuse lint
```

After changing how the script behaves, also try it without touching the installed wallpapers; this downloads about 20 MB:

```sh
XDG_DATA_HOME=/tmp/wallpapers-test ./microsoft-wallpapers.py --install design-to-code
XDG_DATA_HOME=/tmp/wallpapers-test ./microsoft-wallpapers.py --uninstall
```

`requirements-dev.txt` pins every tool and dependency. To update it, install the new versions of `ruff`, `mypy` and `reuse` into an empty environment and write out `pip freeze`.

## Conventions

- Python 3.10 or later, standard library only.
- Keep the command line minimal: before adding an option or action, see whether an existing one, a group argument or `--help` already covers it. Options have a short and a long form.
- Download only over HTTPS from Microsoft's own domains.
- Comments are line comments in full English sentences with American spelling. They explain why, not what. No docstrings.
- Every file states its copyright and license in SPDX lines, or in `REUSE.toml` if it cannot hold comments. The project is MIT-licensed; tooling files are CC0-1.0.
- Commit messages follow Conventional Commits, one logical change per commit.
- The version in `wallpapers.json` follows Semantic Versioning. Breaking changes bump the major version, new features the minor version, fixes the patch version.
- No emoji.
- Update this file when a change makes it outdated.

## Screenshots

`cards-light.webp` and `cards-dark.webp` are cropped from Plasma's wallpaper settings showing 12 chosen wallpapers. To recreate them without touching your own settings:

1. Install the wallpapers with `XDG_DATA_HOME` set to a scratch folder and keep only the chosen ones.
2. Make a scratch folder of symlinks to everything in `/usr/share` except `wallpapers`.
3. In a scratch configuration folder, write `plasma-org.kde.plasma.desktop-appletsrc` with one desktop containment: your current `activityId`, `lastScreen=0`, `plugin=org.kde.plasma.folder`, `wallpaperplugin=org.kde.image`, and an `Image` that does not exist, so that no card is marked as current.
4. In a scratch state folder, write `systemsettingsstaterc` with a window size of 1300x1100, which gives four columns.
5. Close System Settings, then run `systemsettings kcm_wallpaper` with `XDG_DATA_HOME`, `XDG_DATA_DIRS`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME` and `XDG_CACHE_HOME` pointing to the scratch folders.
6. Capture the window with `spectacle --background --nonotify --activewindow --no-decoration --no-shadow --delay 6000 --output <file>`.
7. For the dark version, copy `/usr/share/color-schemes/BreezeDark.colors` to `kdeglobals` in the scratch configuration folder and repeat.
8. Crop both captures to the cards, with the same margins, and save them as WebP at quality 90.
