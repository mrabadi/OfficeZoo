# OfficeZoo

## Install on Ubuntu

From an existing OfficeZoo checkout on `master`, copy and paste:

```sh
git pull --ff-only origin master && ./install
```

You can also run `./update` from the checkout to do both steps.

For a first install, copy and paste:

```sh
git clone https://github.com/mrabadi/OfficeZoo.git && cd OfficeZoo && ./install
```

`./install` fetches the latest OfficeZoo `.deb` and the current OwlDocs, TigerSheets, ApeTek, and FrogSketch packages from GitHub. It uses APT to install the launcher and any missing or outdated apps in one transaction. The full suite currently supports **64-bit x86 (`amd64`)**. Run it in a terminal with `curl` installed and approve the administrator prompt if packages need to be installed.

To install just the launcher package, download the `officezoo_*_all.deb` asset from [the latest release](https://github.com/mrabadi/OfficeZoo/releases/latest) and open it with Ubuntu's software installer.

Open **OfficeZoo** from **Show Applications** and add it to Favorites to give the suite one dock slot. OfficeZoo checks the launcher and each app for updates on startup. Use **Install OfficeZoo apps** for missing apps, or apply available updates from the launcher. When the launcher itself has an update, select **Update OfficeZoo** and reopen it after installation. It keeps installed versions that are newer than the published versions and opens installed apps while offline.

Right-click the OfficeZoo icon in the dock to open OwlDocs, TigerSheets, ApeTek, or FrogSketch directly. A regular click opens the OfficeZoo window for app status and updates.

When a tracked GitHub branch advances, OfficeZoo offers **Update from main** or **Update from master** once GitHub Actions has built the package for that exact commit. While the build is pending, you can still use the published release. Regular and bulk updates use published releases. To opt in from the terminal, run `officezoo install --branch frogsketch` (substitute the app ID as needed).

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
