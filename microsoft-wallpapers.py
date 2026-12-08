#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Maxim Altoukhov
# SPDX-License-Identifier: MIT
"""Install Microsoft wallpapers on KDE Plasma.

Downloads the wallpapers listed in wallpapers.json from Microsoft's servers,
verifies their SHA-256 checksums and installs them as Plasma wallpaper
packages, either directly or through locally built deb or rpm packages (one
per group), so that the images never have to be redistributed.

Each wallpaper package is a directory:

    <Id>/metadata.json
    <Id>/contents/images/<file>        light (or only) variant
    <Id>/contents/images_dark/<file>   dark variant, optional

Manifest format (wallpapers.json, next to this script):

    "version"         Release version, also used for built packages.
    "metadata"        metadata.json content common to every wallpaper.
    "sources"         Object mapping the file name of each download to its URL,
                      which must be HTTPS on a Microsoft domain.
    "wallpapers"      Object keyed by wallpaper Id (also the directory name):
      "group"         Group of related wallpapers that can be installed on its
                      own: lowercase letters, digits and hyphens.
      "metadata"      Wallpaper-specific metadata.json content, merged over the
                      common one; KPlugin.Id is set from the key.
      "images"        Light (or only) variant, list of images:
        "file"        Name inside the package: WIDTHxHEIGHT.ext, which Plasma
                      uses to pick the best fit for the screen.
        "source"      Key of the download the image comes from.
        "extract"     Optional: path of the image inside that download, a ZIP
                      file.
        "sha256"      Checksum of the image itself (after extraction).
      "images_dark"   Dark variant, same format, optional.
"""

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

NAME = "microsoft-wallpapers"
SUMMARY = "Microsoft wallpapers for KDE Plasma"
DESCRIPTION = """\
Desktop wallpapers published by Microsoft, with light and dark variants
where available, built locally from images downloaded from Microsoft."""
MAINTAINER = "Maxim Altoukhov <dev@maxalt.pro>"
LICENSE = "Proprietary"

MANIFEST = Path(__file__).with_name("wallpapers.json")
SYSTEM_TARGET = Path("/usr/local/share/wallpapers")
PACKAGE_TARGET = "usr/share/wallpapers"
# Written into every metadata.json; --remove deletes only wallpapers that have it.
MARKER = "X-Microsoft-Wallpapers-Version"
# Only official Microsoft sources; a domain also covers its subdomains.
OFFICIAL_DOMAINS = ("microsoft.com", "microsoft.design", "aka.ms")
VARIANTS = ("images", "images_dark")
SHA256 = re.compile(r"[0-9a-f]{64}")
GROUP = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class BuildError(Exception):
    pass


def unique_keys(pairs: list[tuple[str, object]]) -> dict:
    """Load JSON objects, refusing duplicate keys instead of keeping the last."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise BuildError(f"duplicate key in manifest: {key!r}")
        result[key] = value
    return result


def merge(base: dict, override: dict) -> dict:
    """Return base updated with override; nested objects are merged."""
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = value
    return result


def user_target() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(data) / "wallpapers"


def plain(name: str) -> bool:
    """Whether name works as a file name: not empty, hidden or a path."""
    return bool(name) and not name.startswith(".") and "/" not in name


def official(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and any(
        host == domain or host.endswith(f".{domain}") for domain in OFFICIAL_DOMAINS
    )


def image_problems(image: dict, sources: dict, names: set[str]) -> list[str]:
    """Return the problems of one image; names holds the variant's other files."""
    problems = []
    name = image.get("file", "")
    if not plain(name):
        problems.append("'file' is not a plain file name")
    if name in names:
        problems.append("listed twice")
    if image.get("source") not in sources:
        problems.append(f"unknown source {image.get('source')!r}")
    if not SHA256.fullmatch(image.get("sha256", "")):
        problems.append("'sha256' is not 64 lowercase hex digits")
    return problems


def check(manifest: dict) -> list[str]:
    """Return the problems found in the manifest."""
    problems = []
    sources = manifest["sources"]
    for name, url in sources.items():
        if not plain(name):
            problems.append(f"sources/{name}: not a plain file name")
        if not official(url):
            problems.append(f"sources/{name}: not an official Microsoft HTTPS URL")
    used = set()
    for wallpaper_id, entry in manifest["wallpapers"].items():
        if not GROUP.fullmatch(entry.get("group", "")):
            problems.append(
                f"{wallpaper_id}: 'group' is not lowercase letters, digits and hyphens"
            )
        if not entry.get("images"):
            problems.append(f"{wallpaper_id}: no images")
        for variant in VARIANTS:
            names = set()
            for image in entry.get(variant, []):
                name = image.get("file", "")
                where = f"{wallpaper_id}/{variant}/{name}"
                for problem in image_problems(image, sources, names):
                    problems.append(f"{where}: {problem}")
                names.add(name)
                used.add(image.get("source"))
    for name in sorted(sources.keys() - used):
        problems.append(f"sources/{name}: not used by any image")
    return problems


def groups(wallpapers: dict) -> dict[str, list[str]]:
    """Return the wallpaper Ids of each group, sorted by group name."""
    result = {}
    for wallpaper_id, entry in wallpapers.items():
        result.setdefault(entry["group"], []).append(wallpaper_id)
    return dict(sorted(result.items()))


def fetch(name: str, url: str, downloads: Path) -> Path:
    """Return the file downloaded from url as name, downloading it if needed."""
    path = downloads / name
    if path.exists():
        return path
    print(f"Downloading {url}")
    partial = path.with_name(path.name + ".part")
    try:
        with (
            urllib.request.urlopen(url, timeout=60) as response,
            partial.open("wb") as file,
        ):
            shutil.copyfileobj(response, file)
        partial.replace(path)
    except OSError as error:
        raise BuildError(f"cannot download {url}: {error}") from error
    finally:
        partial.unlink(missing_ok=True)
    return path


def image_data(image: dict, sources: dict, downloads: Path) -> bytes:
    """Return the verified content of a manifest image."""
    source = image["source"]
    path = fetch(source, sources[source], downloads)
    if "extract" in image:
        try:
            with zipfile.ZipFile(path) as archive:
                data = archive.read(image["extract"])
        except (zipfile.BadZipFile, KeyError) as error:
            raise BuildError(
                f"cannot extract {image['extract']!r} from {path}: {error}"
            ) from error
    else:
        data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != image["sha256"]:
        raise BuildError(
            f"checksum mismatch for {image['file']} from {path}:"
            f" expected {image['sha256']}, got {digest}"
        )
    return data


def write_wallpaper(
    wallpaper_id: str, entry: dict, manifest: dict, downloads: Path, target: Path
):
    """Write one wallpaper package into target, replacing any previous copy."""
    metadata = merge(manifest.get("metadata", {}), entry.get("metadata", {}))
    metadata["KPlugin"] = {**metadata.get("KPlugin", {}), "Id": wallpaper_id}
    metadata[MARKER] = manifest["version"]

    # Build in a hidden folder and swap it in when complete, so a failure or an
    # interruption never leaves a half-written package or loses a previous one.
    folder = target / wallpaper_id
    partial = target / f".{wallpaper_id}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    try:
        for variant in VARIANTS:
            for image in entry.get(variant, []):
                path = partial / "contents" / variant / image["file"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(image_data(image, manifest["sources"], downloads))
        text = json.dumps(metadata, indent=4, sort_keys=True, ensure_ascii=False)
        (partial / "metadata.json").write_text(text + "\n", encoding="utf-8")
        if folder.exists():
            shutil.rmtree(folder)
        partial.rename(folder)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def write_all(
    wallpapers: dict, manifest: dict, downloads: Path, target: Path, verb: str
) -> list[str]:
    """Write the wallpapers into target and return the Ids that failed."""
    failed = []
    for wallpaper_id, entry in wallpapers.items():
        try:
            write_wallpaper(wallpaper_id, entry, manifest, downloads, target)
        except (OSError, BuildError) as error:
            print(f"error: {wallpaper_id}: {error}", file=sys.stderr)
            failed.append(wallpaper_id)
        else:
            print(f"{verb} {wallpaper_id}")
    return failed


def installed(target: Path) -> list[str]:
    """Return the Ids of the wallpapers in target that this script installed."""
    found = []
    for path in sorted(target.glob("*/metadata.json")):
        try:
            if MARKER in json.loads(path.read_text(encoding="utf-8")):
                found.append(path.parent.name)
        except (OSError, ValueError):
            pass
    return found


def install(wallpapers: dict, manifest: dict, downloads: Path, target: Path) -> int:
    target.mkdir(parents=True, exist_ok=True)
    failed = write_all(wallpapers, manifest, downloads, target, "Installed")
    # Wallpapers that an earlier version installed but the manifest dropped.
    for wallpaper_id in installed(target):
        if wallpaper_id not in manifest["wallpapers"]:
            shutil.rmtree(target / wallpaper_id)
            print(f"Removed {wallpaper_id}")
    built = len(wallpapers) - len(failed)
    print(f"{built} of {len(wallpapers)} wallpapers installed in {target}")
    return 1 if failed else 0


def remove(target: Path, only: set[str] | None) -> int:
    """Remove installed wallpapers: those in only, or all if it is None."""
    wallpapers = [i for i in installed(target) if only is None or i in only]
    for wallpaper_id in wallpapers:
        shutil.rmtree(target / wallpaper_id)
        print(f"Removed {wallpaper_id}")
    if wallpapers:
        with contextlib.suppress(OSError):
            target.rmdir()  # only if nothing else is left in it
    print(f"{len(wallpapers)} wallpapers removed from {target}")
    return 0


def build_deb(root: Path, name: str, summary: str, version: str) -> Path:
    size = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    description = "\n".join(f" {line}" for line in DESCRIPTION.splitlines())
    control = root / "DEBIAN" / "control"
    control.parent.mkdir()
    control.write_text(
        f"Package: {name}\n"
        f"Version: {version}\n"
        "Architecture: all\n"
        f"Maintainer: {MAINTAINER}\n"
        f"Installed-Size: {-(-size // 1024)}\n"
        "Section: kde\n"
        "Priority: optional\n"
        f"Description: {summary}\n"
        f"{description}\n",
        encoding="utf-8",
    )
    path = Path.cwd() / f"{name}_{version}_all.deb"
    # The images are compressed already; compressing them again only costs time.
    command = ["dpkg-deb", "--root-owner-group", "-Znone", "--build", root, path]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
    return path


def build_rpm(root: Path, work: Path, name: str, summary: str, version: str) -> Path:
    folders = sorted((root / PACKAGE_TARGET).iterdir())
    files = "\n".join(f"/{PACKAGE_TARGET}/{folder.name}" for folder in folders)
    spec = work / f"{name}.spec"
    spec.write_text(
        f"Name: {name}\n"
        f"Version: {version}\n"
        "Release: 1\n"
        f"Summary: {summary}\n"
        f"License: {LICENSE}\n"
        "BuildArch: noarch\n"
        "\n"
        "%description\n"
        f"{DESCRIPTION}\n"
        "\n"
        "%install\n"
        f"cp -al '{root}/.' '%{{buildroot}}/'\n"
        "\n"
        "%files\n"
        f"{files}\n",
        encoding="utf-8",
    )
    command = [
        "rpmbuild",
        "--quiet",
        "-bb",
        "--define",
        f"_topdir {work / 'rpmbuild'}",
        "--define",
        f"_rpmdir {Path.cwd()}",
        "--define",
        "_build_name_fmt %%{NAME}-%%{VERSION}-%%{RELEASE}.%%{ARCH}.rpm",
        # The images are compressed already; compressing them again only costs time.
        "--define",
        "_binary_payload w.ufdio",
        # Nothing to strip, compress or byte-compile in a package of images.
        "--define",
        "__os_install_post %{nil}",
        # Fedora dates builds from %changelog, which this spec does not have.
        "--define",
        "source_date_epoch_from_changelog 0",
        spec,
    ]
    subprocess.run(command, check=True)
    return Path.cwd() / f"{name}-{version}-1.noarch.rpm"


def package(fmt: str, selection: dict, manifest: dict, downloads: Path) -> int:
    """Build one package per group in selection, which maps groups to Ids."""
    tool, provider, installer = {
        "deb": ("dpkg-deb", "dpkg", "apt"),
        "rpm": ("rpmbuild", "rpm-build", "dnf"),
    }[fmt]
    if not shutil.which(tool):
        print(f"error: {tool} not found; install {provider} first", file=sys.stderr)
        return 1
    version = manifest["version"]
    built, failed = [], []
    for group, ids in selection.items():
        name, summary = f"{NAME}-{group}", f"{SUMMARY} ({group})"
        wallpapers = {i: manifest["wallpapers"][i] for i in ids}
        with tempfile.TemporaryDirectory() as work:
            root = Path(work) / "root"
            target = root / PACKAGE_TARGET
            target.mkdir(parents=True)
            if write_all(wallpapers, manifest, downloads, target, "Added"):
                print(
                    f"error: {name}: not built, some wallpapers failed", file=sys.stderr
                )
                failed.append(name)
                continue
            try:
                if fmt == "deb":
                    path = build_deb(root, name, summary, version)
                else:
                    path = build_rpm(root, Path(work), name, summary, version)
            except subprocess.CalledProcessError as error:
                print(
                    f"error: {name}: {tool} failed with exit status {error.returncode}",
                    file=sys.stderr,
                )
                failed.append(name)
                continue
        print(f"Built {path}")
        built.append(path)
    if built:
        files = " ".join(f"./{path.name}" for path in built)
        print(f"Install with: sudo {installer} install {files}")
    return 1 if failed else 0


def parse_args(manifest: dict) -> argparse.Namespace:
    by_group = groups(manifest["wallpapers"])
    width = max(map(len, by_group))
    epilog = "groups (number of wallpapers):\n" + "\n".join(
        f"  {group:<{width}}  {len(ids)}" for group, ids in by_group.items()
    )
    parser = argparse.ArgumentParser(
        description="Install Microsoft wallpapers on KDE Plasma.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    parser.add_argument(
        "groups",
        nargs="*",
        metavar="GROUP",
        help="act only on these groups, listed below (default: all)",
    )
    actions = parser.add_argument_group("actions (exactly one)")
    action = actions.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "-i", "--install", action="store_true", help="install the wallpapers"
    )
    action.add_argument(
        "-r", "--remove", action="store_true", help="remove installed wallpapers"
    )
    action.add_argument(
        "-p",
        "--package",
        choices=("deb", "rpm"),
        metavar="FORMAT",
        help="build a deb or rpm package in the current folder",
    )
    options = parser.add_argument_group("options")
    options.add_argument(
        "-s",
        "--system",
        action="store_true",
        help="with -i or -r: all users (/usr/local/share/wallpapers) instead of"
        " the current user (~/.local/share/wallpapers); needs root",
    )
    options.add_argument(
        "-d",
        "--downloads",
        type=Path,
        metavar="DIR",
        help="keep downloaded files in DIR and reuse them",
    )
    options.add_argument("-h", "--help", action="help", help="show this help and exit")
    options.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"{NAME} {manifest['version']}",
        help="show the version and exit",
    )
    args = parser.parse_args()

    if args.package and args.system:
        parser.error(
            "--system does not apply to --package: packages install for all users"
        )
    if args.remove and args.downloads:
        parser.error("--downloads does not apply to --remove")
    unknown = sorted(set(args.groups) - by_group.keys())
    if unknown:
        parser.error(f"unknown group: {', '.join(unknown)}; see --help for the list")
    root = os.geteuid() == 0
    if args.system and not root:
        parser.error("--system needs root: run with sudo")
    if root and not args.system and not args.package:
        parser.error("running as root: add --system to act for all users")
    return args


def main() -> int:
    os.umask(0o022)  # installed files must be readable by everyone, even under sudo
    # Keep progress and errors in order when output goes to a log.
    sys.stdout.reconfigure(line_buffering=True)
    try:
        with MANIFEST.open(encoding="utf-8") as file:
            manifest = json.load(file, object_pairs_hook=unique_keys)
    except (OSError, ValueError, BuildError) as error:
        print(f"error: {MANIFEST}: {error}", file=sys.stderr)
        return 1
    problems = check(manifest)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        return 1
    args = parse_args(manifest)
    # Some servers (microsoft.design) refuse Python's default user agent.
    opener = urllib.request.build_opener()
    opener.addheaders = [("User-Agent", f"{NAME}/{manifest['version']}")]
    urllib.request.install_opener(opener)
    by_group = groups(manifest["wallpapers"])
    selection = {group: by_group[group] for group in args.groups or by_group}
    wallpapers = {
        i: manifest["wallpapers"][i] for ids in selection.values() for i in ids
    }
    target = SYSTEM_TARGET if args.system else user_target()
    if args.remove:
        return remove(target, set(wallpapers) if args.groups else None)

    with tempfile.TemporaryDirectory() as temporary:
        downloads = args.downloads or Path(temporary)
        downloads.mkdir(parents=True, exist_ok=True)
        if args.package:
            return package(args.package, selection, manifest, downloads)
        return install(wallpapers, manifest, downloads, target)


if __name__ == "__main__":
    sys.exit(main())
