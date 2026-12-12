# OfficeZoo

OfficeZoo is a Linux desktop launcher and installer for a suite of independently maintained apps. Open it from **Show Applications** and add it to Favorites to give the suite one dock slot.

## Install on Ubuntu

1. Open [the latest OfficeZoo release](https://github.com/mrabadi/OfficeZoo/releases/latest) and download the `officezoo_*_all.deb` package under **Assets**. Open it with Ubuntu's software installer, or use `sudo apt install ./filename.deb` from the download folder, substituting the downloaded filename.
2. Open **OfficeZoo** from **Show Applications**. If any apps are missing, select **Install OfficeZoo apps**. OfficeZoo downloads the latest available packages for OwlDocs, TigerSheets, ApeTek, and FrogSketch from GitHub and installs them together through APT. The full suite currently supports **64-bit x86 (`amd64`)**.

OfficeZoo checks the launcher and each app for updates on startup. Apply updates in the launcher and reopen it after updating OfficeZoo itself. It keeps installed versions that are newer than the published versions and opens installed apps while offline.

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

Keep the source on `master`. Run `./packaging/build.sh` to build the Ubuntu .deb package into `dist/`. Run `python3 -m officezoo check` from the checkout to compare installed packages with GitHub. Bump `officezoo/version.txt`, commit it on `master`, and push a matching `v<version>` tag to publish the .deb on GitHub Releases through the release workflow.
