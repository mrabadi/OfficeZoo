from pathlib import Path
from threading import Barrier
import unittest
from unittest.mock import Mock, patch

from officezoo.core import GitHub, Release, Status, check_all, install, load_catalog, newer, release_asset
from officezoo.release_web import ReleaseAssets, first_feed_tag


CATALOG = load_catalog()
TIGER = next(item for item in CATALOG if item.id == "tigersheets")


def tiger_release(label="Debian version: 0.3.0~dev.4"):
    return {
        "tag_name": "v0.3.0-dev.4",
        "assets": [{
            "name": "tiger-sheets_0.3.0.dev.4_amd64.deb",
            "state": "uploaded",
            "size": 10,
            "label": label,
            "browser_download_url": "https://github.com/mrabadi/TigerSheets/releases/download/v0.3.0-dev.4/tiger-sheets_0.3.0.dev.4_amd64.deb",
        }],
    }


def package_release(component):
    return Release(
        version="1.1",
        tag="v1.1",
        name=f"{component.package}_1.1_amd64.deb",
        url="https://github.com/example/release.deb",
        size=32 * 1024 * 1024,
        architecture="amd64",
        digest=None,
    )


class CoreTests(unittest.TestCase):
    def test_github_normalized_asset_preserves_debian_ordering(self):
        release = release_asset(TIGER, tiger_release(), "amd64")
        self.assertEqual(release.version, "0.3.0~dev.4")
        self.assertTrue(newer("0.3.0", release.version))
        self.assertFalse(newer(release.version, "0.3.0"))
        with self.assertRaisesRegex(RuntimeError, "no Debian package for arm64"):
            release_asset(TIGER, tiger_release(), "arm64")

    def test_public_asset_metadata_preserves_debian_version_and_digest(self):
        tag = "v0.3.0-dev.4"
        path = f"/{TIGER.repo}/releases/download/{tag}/tiger-sheets_0.3.0.dev.4_amd64.deb"
        digest = "sha256:" + "a" * 64
        parser = ReleaseAssets(TIGER.repo, tag)
        parser.feed(f"""
            <ul>
              <li><a href="/unrelated/project/releases/download/{tag}/other_1.0_amd64.deb">Other</a></li>
              <li><a href="{path}"><span>Debian version: 0.3.0~dev.4</span></a>
                <clipboard-copy value="{digest}"></clipboard-copy>
              </li>
            </ul>
        """)
        self.assertEqual(len(parser.assets), 1)
        release = release_asset(TIGER, {"tag_name": tag, "assets": parser.assets}, "amd64")
        self.assertEqual(release.tag, tag)
        self.assertEqual(release.version, "0.3.0~dev.4")
        self.assertEqual(release.digest, digest)
        self.assertEqual(release.url, f"https://github.com{path}")

    def test_release_feed_uses_first_valid_repository_link(self):
        feed = f"""<feed xmlns="http://www.w3.org/2005/Atom">
            <entry><link rel="alternate" href="https://example.com/{TIGER.repo}/releases/tag/v9.9"/></entry>
            <entry><link rel="alternate" href="https://github.com/unrelated/project/releases/tag/v9.8"/></entry>
            <entry><link rel="self" href="https://github.com/{TIGER.repo}/releases/tag/v9.7"/></entry>
            <entry><link rel="alternate" href="https://github.com/{TIGER.repo}/releases/tag/v0.3.0-dev.4"/></entry>
            <entry><link rel="alternate" href="https://github.com/{TIGER.repo}/releases/tag/v0.3.0-dev.3"/></entry>
        </feed>"""
        self.assertEqual(first_feed_tag(feed, TIGER.repo), "v0.3.0-dev.4")
        self.assertIsNone(first_feed_tag(feed, "someone/else"))

    def test_release_matching_local_version_is_current(self):
        with patch("officezoo.core.installed_version", return_value="0.3.0~dev.4"):
            with patch.object(GitHub, "_json", return_value=tiger_release()):
                status = check_all((TIGER,), GitHub())[TIGER.id]
        self.assertIsNone(status.error)
        self.assertIsNone(status.action)

    def test_install_does_not_start_when_a_release_check_failed(self):
        with patch("officezoo.core.check_all", return_value={
            TIGER.id: Status(None, error="No release"),
        }):
            with patch("officezoo.core._install_packages") as apt:
                with self.assertRaisesRegex(RuntimeError, "TigerSheets: No release"):
                    install((TIGER,), None, [TIGER.id])
        apt.assert_not_called()

    def test_streamed_install_stages_pending_packages_in_parallel(self):
        owl = next(item for item in CATALOG if item.id == "owldocs")
        tiger = TIGER
        ape = next(item for item in CATALOG if item.id == "apetek")
        owl_release, current_release, ape_release = map(package_release, (owl, tiger, ape))
        statuses = {
            owl.id: Status(None, release=owl_release, action="install"),
            tiger.id: Status(current_release.version, release=current_release),
            ape.id: Status("1.0", release=ape_release, action="update"),
        }
        downloads_started = Barrier(2)
        messages = []
        client = Mock(spec=GitHub)

        def download(release, path, on_progress):
            downloads_started.wait(timeout=3)
            on_progress(release.size // 2)
            path.write_bytes(b"staged")

        client.download.side_effect = download

        with (
            patch("officezoo.core.check_all", return_value=statuses),
            patch("officezoo.core._verify_package") as verify,
            patch("officezoo.core._install_packages") as apt,
        ):
            def verify_order(paths, elevate, *, stream):
                self.assertEqual([Path(path).name for path in paths], [owl_release.name, ape_release.name])
                self.assertTrue(all(Path(path).is_file() for path in paths))
                self.assertCountEqual(
                    [call.args[0] for call in verify.call_args_list],
                    [owl, ape],
                )
                self.assertEqual(elevate, "sudo")
                self.assertTrue(stream)

            apt.side_effect = verify_order
            install(
                (owl, tiger, ape),
                client,
                [owl.id, tiger.id, ape.id],
                elevate="sudo",
                progress=messages.append,
                stream_apt=True,
            )

        apt.assert_called_once()
        self.assertEqual(client.download.call_count, 2)
        self.assertEqual(messages[0], "Checking GitHub releases…")
        self.assertIn("OwlDocs: 16 of 32 MiB downloaded.", messages)
        self.assertIn("Verified ApeTek 1.1.", messages)
        self.assertEqual(messages[-1], "Installing 2 packages with APT…")
        self.assertFalse(any(tiger.name in message for message in messages))

    def test_install_never_calls_apt_when_staged_package_fails_validation(self):
        release = package_release(TIGER)
        statuses = {TIGER.id: Status(None, release=release, action="install")}
        client = Mock(spec=GitHub)
        messages = []

        with (
            patch("officezoo.core.check_all", return_value=statuses),
            patch("officezoo.core._verify_package", side_effect=RuntimeError("Package metadata mismatch")),
            patch("officezoo.core._install_packages") as apt,
        ):
            with self.assertRaisesRegex(RuntimeError, "Package metadata mismatch"):
                install((TIGER,), client, [TIGER.id], progress=messages.append)

        client.download.assert_called_once()
        apt.assert_not_called()
        self.assertFalse(any(message.startswith("Installing") for message in messages))


if __name__ == "__main__":
    unittest.main()
