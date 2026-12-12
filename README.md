# OfficeZoo

OfficeZoo is a Linux desktop launcher and installer for a suite of independently maintained apps. Open it from **Show Applications** and add it to Favorites to give the suite one dock slot.

## Install on Ubuntu or Debian

Download [the latest suite installer](https://github.com/mrabadi/OfficeZoo/releases/latest/download/install-officezoo.pyz) and run it in a terminal. The full suite currently has packages for **64-bit x86 (`amd64`)**. Use a desktop with Python 3.10 or newer and APT.

```sh
python3 ~/Downloads/install-officezoo.pyz
```

The installer checks each app's GitHub Releases page and installs OfficeZoo plus any missing or outdated apps in one APT transaction. It asks for package installation permissions when needed. If an installed version is newer than the published version, it keeps the installed version. The launcher also opens installed apps offline.

OfficeZoo checks the launcher and each app on startup. Use **Check for updates** to refresh or the row and batch actions to approve installation. Reopen OfficeZoo after its own package updates. The OfficeZoo [Releases page](https://github.com/mrabadi/OfficeZoo/releases/latest) also offers the launcher-only Debian package.

## Apps

| App | Source | Current downloads |
| --- | --- | --- |
| OwlDocs | [Repository](https://github.com/mrabadi/OwlDocs) | [Latest release](https://github.com/mrabadi/OwlDocs/releases/latest) |
| TigerSheets | [Repository](https://github.com/mrabadi/TigerSheets) | [Releases, including the development build](https://github.com/mrabadi/TigerSheets/releases) |
| ApeTek | [Repository](https://github.com/mrabadi/ApeTek) | [Latest release](https://github.com/mrabadi/ApeTek/releases/latest) |
| FrogSketch | [Repository](https://github.com/mrabadi/FrogSketch) | [Latest release](https://github.com/mrabadi/FrogSketch/releases/latest) |

[Browse the OfficeZoo repositories on GitHub](https://github.com/search?q=user%3Amrabadi+topic%3Aofficezoo&type=repositories). Each app owns its development and release cadence, and the launcher resolves releases dynamically.

## Publish an app release

1. Publish a GitHub Release in the app's own repository. Upload one Debian package per supported architecture using `<package>_<debian-version>_<architecture>.deb`. The Debian package name and desktop ID should match [`officezoo/catalog.json`](officezoo/catalog.json).
2. If GitHub alters any characters in the filename, set the asset's display label to `Debian version: <exact version from dpkg-deb>`. GitHub normalizes `~` in a filename, which is why the TigerSheets prerelease uses a label. OfficeZoo validates downloaded package metadata and checks GitHub's SHA-256 digest when provided.
3. Publish stable releases normally. OfficeZoo checks GitHub's latest stable release, with an opt-in prerelease fallback for apps that have yet to publish a stable release. TigerSheets currently uses that fallback.

To add an app, give its repository the `officezoo` topic, add a catalog entry and a row above, and publish a new OfficeZoo version. Existing launchers flag the new OfficeZoo version on startup and learn about the added app after the launcher update.

## Build and release OfficeZoo

Keep the source on `master`. Run `./packaging/build.sh` to build the Debian package and suite installer into `dist/`. Run `python3 -m officezoo check` from the checkout to compare installed packages with GitHub. Bump `officezoo/version.txt`, commit it on `master`, and push a matching `v<version>` tag to publish both GitHub Release assets through the release workflow.
