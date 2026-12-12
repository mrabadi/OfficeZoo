"""Resolve, verify and install the OfficeZoo catalog's GitHub releases."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from hashlib import sha256
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Lock
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .release_web import BRANCH_TAG_PREFIX, ReleaseAssets, first_commit_sha, first_feed_tag, tag_from_url


RESOURCES = files("officezoo")
VERSION = RESOURCES.joinpath("version.txt").read_text().strip()
GITHUB_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}


@dataclass(frozen=True)
class Component:
    id: str
    name: str
    repo: str
    package: str
    desktop_id: str
    icon: str
    is_launcher: bool = False
    allow_prerelease: bool = False
    branch: str | None = None


@dataclass(frozen=True)
class Release:
    version: str
    tag: str
    name: str
    url: str
    size: int | None
    architecture: str
    digest: str | None


@dataclass(frozen=True)
class Status:
    installed: str | None
    release: Release | None = None
    error: str | None = None
    action: str | None = None
    branch_release: Release | None = None
    branch_note: str | None = None


def load_catalog():
    catalog = tuple(
        Component(**entry)
        for entry in json.loads(RESOURCES.joinpath("catalog.json").read_text())
    )
    if len({item.id for item in catalog}) != len(catalog):
        raise RuntimeError("The OfficeZoo catalog has duplicate component IDs.")
    if len({item.package for item in catalog}) != len(catalog):
        raise RuntimeError("The OfficeZoo catalog has duplicate Debian packages.")
    if sum(item.is_launcher for item in catalog) != 1:
        raise RuntimeError("The OfficeZoo catalog needs exactly one launcher.")
    for item in catalog:
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", item.repo):
            raise RuntimeError(f"{item.name} has an invalid GitHub repository.")
    return catalog


def _git_url(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in GITHUB_HOSTS:
        raise RuntimeError("GitHub returned an unexpected download host.")
    return url


class GitHubApiLimited(RuntimeError):
    """The anonymous REST API refused more requests."""


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirect = super().redirect_request(req, fp, code, msg, headers, _git_url(newurl))
        if req.get_method() == "HEAD":
            redirect.method = "HEAD"
        return redirect


class GitHub:
    def __init__(self):
        self.opener = build_opener(GitHubRedirects())
        self._api_limited = Event()
        self.architecture = subprocess.check_output(
            ["/usr/bin/dpkg", "--print-architecture"], text=True
        ).strip()

    def _open(self, url, accept, method=None):
        return self.opener.open(
            Request(_git_url(url), headers={
                "Accept": accept,
                "User-Agent": f"OfficeZoo/{VERSION}",
            }, method=method),
            timeout=20,
        )

    def _json(self, endpoint):
        try:
            with self._open(f"https://api.github.com{endpoint}", "application/vnd.github+json") as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 404:
                raise
            if error.code in (403, 429):
                raise GitHubApiLimited("GitHub limited anonymous API access.") from error
            raise RuntimeError(f"GitHub returned HTTP {error.code} while checking releases.") from error
        except (URLError, TimeoutError, ValueError, OSError) as error:
            raise RuntimeError(f"Could not read GitHub release information: {error}") from error

    def latest(self, component):
        if not self._api_limited.is_set():
            try:
                return self._api_latest(component)
            except GitHubApiLimited:
                self._api_limited.set()
        return self._web_latest(component)

    def _web_latest(self, component):
        repository = f"https://github.com/{component.repo}"
        try:
            with self._open(f"{repository}/releases/latest", "text/html") as response:
                tag = tag_from_url(response.geturl(), component.repo)
            if tag is None and component.allow_prerelease:
                with self._open(f"{repository}/releases.atom", "application/atom+xml") as response:
                    tag = first_feed_tag(response.read(2 * 1024 * 1024), component.repo)
            if tag is None:
                raise RuntimeError("No published GitHub release was found.")
            return self._web_release(component, tag)
        except (URLError, TimeoutError, ValueError, SyntaxError, OSError) as error:
            raise RuntimeError(f"Could not read GitHub's public release for {component.name}: {error}") from error

    def _web_release(self, component, tag):
        repository = f"https://github.com/{component.repo}"
        parser = ReleaseAssets(component.repo, tag)
        with self._open(
            f"{repository}/releases/expanded_assets/{quote(tag, safe='')}", "text/html"
        ) as response:
            parser.feed(response.read(2 * 1024 * 1024).decode("utf-8"))
        parser.close()
        release = release_asset(
            component, {"tag_name": tag, "assets": parser.assets}, self.architecture
        )
        if not release.digest:
            raise RuntimeError(f"GitHub has no public SHA-256 digest for {release.name}.")
        with self._open(release.url, "application/octet-stream", method="HEAD") as response:
            size = int(response.headers.get("Content-Length") or 0)
        if size <= 0:
            raise RuntimeError(f"GitHub did not provide a download size for {release.name}.")
        return replace(release, size=size)

    def _commit_at(self, component, ref):
        repository = f"https://github.com/{component.repo}"
        feed_url = f"{repository}/commits/{quote(ref, safe='')}.atom"
        with self._open(feed_url, "application/atom+xml") as response:
            return first_commit_sha(response.read(2 * 1024 * 1024), component.repo)

    def branch_latest(self, component, existing, release):
        head = self._commit_at(component, component.branch)
        if not head:
            raise RuntimeError(f"GitHub did not report the {component.branch} commit.")

        suffix = rf"\+officezoo\.[0-9]+\.{head[:12]}$"
        if existing and re.search(suffix, existing):
            return None, None

        try:
            branch_release = self._web_release(component, BRANCH_TAG_PREFIX + head)
        except HTTPError as error:
            if error.code != 404:
                raise
            if release:
                try:
                    if self._commit_at(component, release.tag) == head:
                        return None, None
                except (URLError, ValueError, SyntaxError, OSError):
                    pass
            return None, f"Waiting for a {component.branch} build at {head[:7]}."

        if not re.search(suffix, branch_release.version):
            raise RuntimeError(f"The {component.branch} package version does not match commit {head[:7]}.")
        if existing is None or newer(branch_release.version, existing):
            return branch_release, None
        return None, None

    def _api_latest(self, component):
        endpoint = f"/repos/{component.repo}/releases"
        try:
            data = self._json(f"{endpoint}/latest")
        except HTTPError as error:
            if not component.allow_prerelease:
                raise RuntimeError("No published stable GitHub release was found.") from error
            try:
                releases = self._json(f"{endpoint}?per_page=100")
            except HTTPError as listings_error:
                raise RuntimeError(f"Could not find the GitHub release list for {component.repo}.") from listings_error
            published = [
                release for release in releases
                if release.get("published_at")
                and not release["draft"]
                and not release["tag_name"].startswith(BRANCH_TAG_PREFIX)
            ]
            if not published:
                raise RuntimeError("No published GitHub release was found.") from error
            stable = [release for release in published if not release["prerelease"]]
            data = max(stable or published, key=lambda release: release["published_at"])
        return release_asset(component, data, self.architecture)

    def download(self, release, destination, on_progress=None):
        checksum = sha256()
        received = 0
        try:
            with self._open(release.url, "application/octet-stream") as response, destination.open("xb") as output:
                while block := response.read(1024 * 1024):
                    received += len(block)
                    if received > release.size:
                        raise RuntimeError(f"{release.name} is larger than GitHub reported.")
                    output.write(block)
                    checksum.update(block)
                    if on_progress is not None:
                        on_progress(received)
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"Could not download {release.name}: {error}") from error
        if received != release.size:
            raise RuntimeError(f"{release.name} was only partially downloaded.")
        if release.digest and f"sha256:{checksum.hexdigest()}" != release.digest.lower():
            raise RuntimeError(f"{release.name} failed its GitHub SHA-256 check.")


def release_asset(component, data, architecture):
    package = re.escape(component.package)
    pattern = re.compile(rf"{package}_([0-9][0-9A-Za-z.+:~\-]*)_({re.escape(architecture)}|all)\.deb")
    candidates = []
    for asset in data["assets"]:
        match = pattern.fullmatch(asset["name"])
        if not match or asset["state"] != "uploaded":
            continue
        size = asset.get("size")
        if size is not None and size <= 0:
            continue
        version, asset_arch = match.groups()
        # GitHub normalizes some characters in asset names (for example "~").
        label = asset.get("label") or ""
        if label.startswith("Debian version: "):
            version = label.removeprefix("Debian version: ")
        if subprocess.run(
            ["/usr/bin/dpkg", "--validate-version", version], capture_output=True, check=False
        ).returncode:
            raise RuntimeError(f"{asset['name']} has an invalid Debian version.")
        url = _git_url(asset["browser_download_url"])
        if urlsplit(url).netloc != "github.com":
            raise RuntimeError("The release does not provide a GitHub-hosted Debian package.")
        candidates.append(Release(
            version, data["tag_name"], asset["name"], url, size,
            asset_arch, asset.get("digest")
        ))
    native = [asset for asset in candidates if asset.architecture == architecture]
    compatible = native or candidates
    if len(compatible) != 1:
        tag = data["tag_name"]
        if not compatible:
            raise RuntimeError(f"Release {tag} has no Debian package for {architecture}.")
        raise RuntimeError(f"Release {tag} has multiple matching Debian packages for {architecture}.")
    return compatible[0]


def installed_version(component):
    result = subprocess.run(
        ["/usr/bin/dpkg-query", "--show", "--showformat=${db:Status-Status}\t${Version}", component.package],
        capture_output=True, text=True, check=False,
    )
    status, _, version = result.stdout.partition("\t")
    return version.strip() if result.returncode == 0 and status == "installed" else None


def newer(version, existing):
    return subprocess.run(
        ["/usr/bin/dpkg", "--compare-versions", version, "gt", existing], check=False
    ).returncode == 0


def _check(component, client, include_branch=False):
    existing = installed_version(component)
    status = Status(existing)
    try:
        release = client.latest(component)
        action = None
        if existing is None:
            action = "install"
        elif newer(release.version, existing):
            action = "update"
        status = replace(status, release=release, action=action)
    except (RuntimeError, KeyError, TypeError, AttributeError, ValueError) as error:
        status = replace(status, error=str(error))

    if include_branch and component.branch:
        try:
            branch_release, branch_note = client.branch_latest(component, existing, status.release)
        except (RuntimeError, URLError, ValueError, SyntaxError, OSError) as error:
            branch_release = None
            branch_note = f"Could not check {component.branch}: {error}"
        status = replace(status, branch_release=branch_release, branch_note=branch_note)
    return status


def check_all(catalog, client, include_branch=False):
    with ThreadPoolExecutor(max_workers=6) as pool:
        checks = pool.map(lambda component: _check(component, client, include_branch), catalog)
        return {component.id: status for component, status in zip(catalog, checks)}


def _verify_package(component, release, path):
    result = subprocess.run(
        ["/usr/bin/dpkg-deb", "--showformat=${Package}\t${Version}\t${Architecture}", "--show", str(path)],
        capture_output=True, text=True, check=False,
    )
    expected = f"{component.package}\t{release.version}\t{release.architecture}"
    if result.returncode or result.stdout.strip() != expected:
        raise RuntimeError(f"{release.name} does not match the release's package name, version and architecture.")


def _install_packages(paths, elevate, stream=False):
    command = ["/usr/bin/apt-get", "-o", "DPkg::Lock::Timeout=30", "install", "--yes", "--", *paths]
    if os.geteuid() != 0:
        if not elevate:
            raise RuntimeError("Installing OfficeZoo requires system package permissions.")
        helper = "sudo" if elevate == "sudo" else "pkexec"
        executable = shutil.which(helper)
        if not executable:
            raise RuntimeError(f"Could not find {helper} to authorize Debian package installation.")
        command.insert(0, executable)
    env = dict(os.environ, LC_ALL="C.UTF-8")
    result = subprocess.run(command, capture_output=not stream, text=True, check=False, env=env)
    if result.returncode:
        lines = ((result.stderr or "").strip() or (result.stdout or "").strip()).splitlines()
        detail = "\n".join(lines[-12:]) or f"Exit code {result.returncode}."
        raise RuntimeError(f"Package installation did not finish.\n{detail}")


def _download_package(component, release, client, directory, report):
    mib = 1024 * 1024
    report(f"Downloading {component.name} {release.version} ({release.size / mib:.1f} MiB)…")
    # Keep concurrent output readable, with a few intermediate updates for large files.
    interval = max(8 * mib, release.size // 4)
    next_update = interval

    def download_progress(received):
        nonlocal next_update
        if next_update <= received < release.size:
            report(f"{component.name}: {received / mib:.0f} of {release.size / mib:.0f} MiB downloaded.")
            next_update += interval

    destination = directory / release.name
    client.download(release, destination, on_progress=download_progress)
    _verify_package(component, release, destination)
    report(f"Verified {component.name} {release.version}.")
    return str(destination)


def install(catalog, client, ids, elevate=True, progress=None, stream_apt=False, branch=False):
    progress_lock = Lock()

    def report(message):
        if progress is not None:
            with progress_lock:
                progress(message)

    ids = set(ids)
    components = tuple(component for component in catalog if component.id in ids)
    if len(components) != len(ids):
        known = {component.id for component in components}
        raise RuntimeError(f"Unknown OfficeZoo component(s): {', '.join(sorted(ids - known))}.")

    if branch and any(not item.branch for item in components):
        raise RuntimeError("Only OfficeZoo apps with a configured GitHub branch support branch builds.")

    report("Checking GitHub branches…" if branch else "Checking GitHub releases…")
    statuses = check_all(components, client, include_branch=True) if branch else check_all(components, client)
    errors = []
    pending = []
    for item in components:
        status = statuses[item.id]
        error = status.branch_note if branch else status.error
        release = status.branch_release if branch else status.release if status.action else None
        if error:
            errors.append(f"{item.name}: {error}")
        elif release:
            pending.append((item, release))
    if errors:
        raise RuntimeError("\n".join(errors))
    if not pending:
        return

    count = len(pending)
    noun = "package" if count == 1 else "packages"
    total_mib = sum(release.size for _, release in pending) / (1024 * 1024)
    report(f"Preparing {count} {noun} ({total_mib:.1f} MiB total)…")
    with TemporaryDirectory(prefix="officezoo-") as temp:
        directory = Path(temp)
        # Allow APT's unprivileged download user to read these public packages.
        directory.chmod(0o755)

        def stage(item):
            component, release = item
            return _download_package(component, release, client, directory, report)

        with ThreadPoolExecutor(max_workers=min(3, count)) as pool:
            paths = list(pool.map(stage, pending))
        report(f"Installing {count} {noun} with APT…")
        _install_packages(paths, elevate, stream=stream_apt)
