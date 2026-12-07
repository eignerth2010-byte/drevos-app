"""Corrupted or unsafe public downloads must fail before touching installed services."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from drevos_maintenance.updater import manifest, unpack


class PiUpdateTests(unittest.TestCase):
    def test_only_owned_release_assets_and_strict_digests_are_accepted(self):
        value = {"version": "0.2.0", "url": "https://github.com/eignerth2010-byte/drevos-app/releases/download/v0.7.0-preview.1/drevos-pi-0.2.0.zip", "sha256": "ab" * 32}
        self.assertEqual(manifest(json.dumps(value)), value)
        for url in (value["url"].replace("eignerth2010-byte", "attacker"), value["url"] + "?redirect=x", value["url"].replace("https:", "http:")):
            with self.assertRaises(ValueError):
                manifest(json.dumps({**value, "url": url}))

    def archive(self, files):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name, value in files:
                archive.writestr(name, value)
        return stream.getvalue()

    def test_checksum_traversal_symlink_and_duplicate_rejected(self):
        link = zipfile.ZipInfo("scripts/link")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        bad = [self.archive([("../escape", "bad")]), self.archive([("scripts/../../escape", "bad")]),
               self.archive([(link, "/etc/passwd")]), self.archive([("scripts/a", "a"), ("scripts/a", "b")])]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for content in bad:
                file = root / "bad.zip"
                file.write_bytes(content)
                with self.assertRaises(ValueError):
                    unpack(file, root / "out", hashlib.sha256(content).hexdigest())
                self.assertFalse((root / "escape").exists())
            with self.assertRaises(ValueError):
                unpack(file, root / "out", "00" * 32)

    def test_valid_minimal_bundle_is_extracted(self):
        content = self.archive([("scripts/install-pi.py", "# synthetic installer\n")])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "pi.zip"
            file.write_bytes(content)
            unpack(file, root / "out", hashlib.sha256(content).hexdigest())
            self.assertTrue((root / "out/scripts/install-pi.py").is_file())
