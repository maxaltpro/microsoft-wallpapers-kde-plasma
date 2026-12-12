<!-- SPDX-FileCopyrightText: 2026 Maxim Altoukhov <dev@maxalt.pro> -->
<!-- SPDX-License-Identifier: MIT -->

# Microsoft wallpapers for KDE Plasma

Installs the desktop wallpapers Microsoft publishes as native Plasma
wallpapers, with their light and dark variants.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="screenshots/cards-dark.webp">
  <img alt="Twelve of the wallpapers as Plasma's wallpaper settings show them" src="screenshots/cards-light.webp">
</picture>

Microsoft offers these wallpapers as free downloads, but their redistribution
terms are unclear, and distributions' package repositories may not accept them.
So instead of shipping the images, the script downloads them from Microsoft at
install time and checks them against known checksums.

## Usage

The script uses only Python's standard library, so there are no pip modules or
other dependencies to install. It needs Python 3.10 or later, network access to
download the wallpapers, and `wallpapers.json` from this repository next to it.
Dark variants need Plasma 5.26 or later.

```sh
git clone https://github.com/maxaltpro/microsoft-wallpapers-kde-plasma.git
cd microsoft-wallpapers-kde-plasma

./microsoft-wallpapers.py --install                    # install for the current user
./microsoft-wallpapers.py --install opaline nostalgic  # install only these groups
sudo ./microsoft-wallpapers.py --install --system      # install for all users

./microsoft-wallpapers.py --uninstall                  # uninstall
./microsoft-wallpapers.py --uninstall opaline          # uninstall only this group
sudo ./microsoft-wallpapers.py --uninstall --system    # uninstall for all users
```

The wallpapers then appear in Plasma's wallpaper settings. `--help` lists all
options and groups.

If you want your native package manager to manage the wallpapers, the script
can build `.rpm` or `.deb` packages instead, one per group:

```sh
./microsoft-wallpapers.py --package rpm                # or --package deb
```

Install them with the command the script prints, and uninstall them like any
other package, e.g. `sudo dnf remove microsoft-wallpapers-opaline`. Building
needs `rpmbuild` (package `rpm-build`) or `dpkg-deb`.

## License

The script is MIT-licensed. The wallpapers belong to Microsoft and are not
covered by that license. This project is not affiliated with Microsoft.
