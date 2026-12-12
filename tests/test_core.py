import unittest
from unittest.mock import patch

from officezoo.core import GitHub, Status, check_all, install, load_catalog, newer, release_asset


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


class CoreTests(unittest.TestCase):
    def test_github_normalized_asset_preserves_debian_ordering(self):
        release = release_asset(TIGER, tiger_release(), "amd64")
        self.assertEqual(release.version, "0.3.0~dev.4")
        self.assertTrue(newer("0.3.0", release.version))
        self.assertFalse(newer(release.version, "0.3.0"))
        with self.assertRaisesRegex(RuntimeError, "no Debian package for arm64"):
            release_asset(TIGER, tiger_release(), "arm64")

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


if __name__ == "__main__":
    unittest.main()
