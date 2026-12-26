import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from prepare_r2_release import (build_manifest, check_config, fingerprint,
                                inspect_archive, verify_public)


class ReleasePreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "PEHR_0.7.0.zip"
        self.entries = {
            "GhostsVsThieves.exe": b"bootstrap",
            "GhostsVsThieves/Binaries/Win64/GhostsVsThieves-Win64-Shipping.exe": b"shipping",
            "GhostsVsThieves/Content/Paks/GhostsVsThieves-Windows.pak": b"pak",
        }

    def write_zip(self, entries):
        with zipfile.ZipFile(self.path, "w") as archive:
            for name, content in entries.items():
                archive.writestr(name, content)

    def test_valid_layout(self):
        self.write_zip(self.entries)
        inspect_archive(self.path)

    def test_steam_only_rejected(self):
        entries = dict(self.entries)
        entries["HauntedRobberies.exe"] = entries.pop("GhostsVsThieves.exe")
        self.write_zip(entries)
        with self.assertRaisesRegex(ValueError, "current launcher"):
            inspect_archive(self.path)

    def test_debug_file_rejected(self):
        self.write_zip(dict(self.entries, **{"foo.pdb": b"debug"}))
        with self.assertRaisesRegex(ValueError, "Debug symbols"):
            inspect_archive(self.path)

    def test_path_traversal_rejected(self):
        self.write_zip(dict(self.entries, **{"../foo.exe": b"unsafe"}))
        with self.assertRaisesRegex(ValueError, "Unsafe ZIP"):
            inspect_archive(self.path)

    def test_nonshipping_rejected(self):
        entries = dict(self.entries)
        del entries["GhostsVsThieves/Binaries/Win64/GhostsVsThieves-Win64-Shipping.exe"]
        self.write_zip(entries)
        with self.assertRaisesRegex(ValueError, "Shipping"):
            inspect_archive(self.path)

    def test_wrong_project_version_rejected(self):
        config = self.root / "DefaultGame.ini"
        config.write_text("ProjectVersion=0.3.5\n")
        with self.assertRaisesRegex(ValueError, "ProjectVersion"):
            check_config(config, "0.7.0")
        config.write_text("ProjectVersion=0.7.0\n")
        check_config(config, "0.7.0")

    def test_fingerprint_and_manifest(self):
        size, sha = fingerprint(io.BytesIO(b"abc"))
        self.assertEqual(size, 3)
        self.assertEqual(sha, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        manifest = build_manifest("0.7.0", size, sha, "2026-12-25T00:00:00Z")
        self.assertEqual(manifest["package"]["sizeBytes"], size)
        self.assertEqual(manifest["package"]["url"],
                         "https://downloads.grandmishap.com/PEHR_0.7.0.zip")

    def test_remote_hash_gate(self):
        url = "https://downloads.grandmishap.com/PEHR_0.7.0.zip"
        class Response(io.BytesIO):
            status = 200
            headers = {"Content-Length": "3"}
            def geturl(self):
                return url
        size, sha = fingerprint(io.BytesIO(b"abc"))
        with patch("urllib.request.urlopen", return_value=Response(b"abc")):
            verify_public(url, size, sha)
        with patch("urllib.request.urlopen", return_value=Response(b"xyz")):
            with self.assertRaisesRegex(ValueError, "differs"):
                verify_public(url, size, sha)

if __name__ == "__main__":
    unittest.main()
