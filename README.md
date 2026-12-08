# Microsoft wallpapers for KDE Plasma

Installs the desktop wallpapers Microsoft publishes as native Plasma
wallpapers, with their light and dark variants.

Microsoft offers these wallpapers as free downloads, but their redistribution
terms are unclear, and distributions' package repositories may not accept them.
So instead of shipping the images, the script downloads them from Microsoft at
install time and checks them against known checksums.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="screenshots/cards-dark.webp">
  <img alt="Four of the wallpapers as Plasma's wallpaper settings show them" src="screenshots/cards-light.webp">
</picture>

## Usage

Needs Python 3.10 or later; dark variants need Plasma 5.26 or later.

```sh
git clone https://github.com/maxaltpro/microsoft-wallpapers-kde-plasma.git
cd microsoft-wallpapers-kde-plasma

./microsoft-wallpapers.py -i                    # install for the current user
./microsoft-wallpapers.py -i opaline nostalgic  # install only these groups
sudo ./microsoft-wallpapers.py -i -s            # install for all users
./microsoft-wallpapers.py -r                    # remove
```

The wallpapers then appear in Plasma's wallpaper settings. `--help` lists all
options and groups.

To let the package manager own the files instead, build one package per group
and install them with the command the script prints:

```sh
./microsoft-wallpapers.py -p rpm                # or -p deb
```

This needs `rpmbuild` (package `rpm-build`) or `dpkg-deb`.

## License

The script is MIT-licensed. The wallpapers belong to Microsoft and are not
covered by that license. This project is not affiliated with Microsoft.
