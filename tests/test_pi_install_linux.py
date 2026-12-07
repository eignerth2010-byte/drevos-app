"""Exercise installer staging/rollback entirely in a temporary filesystem."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from drevos_maintenance import updater


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux symlinks required")
class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "input"
        self.source.mkdir()
        self.units = ("drevos-gateway.service", "drevos-cloud.service", "drevos-maintenance.service",
                      "drevos-native-poweroff.service", "drevos-native-poweroff.path")
        (self.source / "systemd").mkdir()
        for unit in self.units:
            (self.source / "systemd" / unit).write_text("new fixture unit\n")
        for name in ("drevos_gateway", "drevos_maintenance", "cloud_agent", "scripts", "cloud"):
            (self.source / name).mkdir()
        (self.source / "pyproject.toml").write_text("# fixture\n")
        (self.source / "LICENSE").write_text("# fixture\n")
        for name in ("etc/drevos", "etc/systemd/system", "usr/local/bin", "opt/drevos/old", "run/drevos-maintenance"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.config = self.root / "etc/drevos/gateway.json"
        self.original = json.dumps({"id":"fixture-gateway", "token":"fixture-"+"x"*40, "allow_control":False, "temperature_registers":{"chamber":311,"core":315}}).encode()
        self.config.write_bytes(self.original)
        self.current = self.root / "opt/drevos/current"
        self.old = self.root / "opt/drevos/old"
        self.current.symlink_to(self.old)
        for unit in self.units:
            (self.root / "etc/systemd/system" / unit).write_text("previous fixture unit\n")
        (self.root / "usr/local/bin/drevos-update").write_text("previous fixture updater\n")
        self.calls = []
        self.fail = None

    def tearDown(self):
        self.temporary.cleanup()

    def mapped(self, value):
        value = Path(value)
        if str(value).startswith(("/opt/drevos", "/etc/drevos", "/etc/systemd", "/usr/local/bin", "/run/drevos")):
            return self.root / str(value).lstrip("/")
        return value

    def command(self, args, check=True):
        args = [str(x) for x in args]
        self.calls.append(args)
        if self.fail and self.fail(args) and check:
            raise subprocess.CalledProcessError(1, args)
        return SimpleNamespace(returncode=0)

    def install(self, live=False):
        with patch.object(updater, "Path", side_effect=self.mapped), \
             patch.object(updater, "run", side_effect=self.command), \
             patch.object(updater.subprocess, "run", return_value=SimpleNamespace(returncode=0)), \
             patch.object(updater, "active", side_effect=lambda u: u == "drevos-gateway.service"), \
             patch.object(updater, "oven_idle", return_value=True), \
             patch.object(updater.shutil, "chown"), \
             patch("drevos_maintenance.cli.owner_request", return_value={"active":live}):
            updater.install(self.source)

    def test_prepared_update_preserves_every_private_config_byte(self):
        self.install()
        self.assertNotEqual(self.current.resolve(), self.old)
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertTrue(any(c == ["systemctl","restart","drevos-maintenance.service"] for c in self.calls))

    def test_active_maintenance_defers_its_own_restart(self):
        self.install(live=True)
        self.assertTrue((self.root / "run/drevos-maintenance/restart.pending").exists())
        self.assertFalse(any(c == ["systemctl","restart","drevos-maintenance.service"] for c in self.calls))

    def test_service_restart_failure_rolls_back_units_executables_and_config(self):
        self.fail = lambda c: c == ["systemctl","restart","drevos-gateway.service"]
        with self.assertRaises(subprocess.CalledProcessError):
            self.install()
        self.assertEqual(self.current.resolve(),self.old)
        self.assertEqual(self.config.read_bytes(),self.original)
        self.assertEqual((self.root / "usr/local/bin/drevos-update").read_text(),"previous fixture updater\n")
        for unit in self.units:
            self.assertEqual((self.root / "etc/systemd/system" / unit).read_text(),"previous fixture unit\n")

    def test_failed_preparation_does_not_replace_the_active_program(self):
        self.fail = lambda c: len(c)>1 and c[1] == "install"
        with self.assertRaises(subprocess.CalledProcessError):
            self.install()
        self.assertEqual(self.current.resolve(),self.old)
        self.assertEqual(self.config.read_bytes(),self.original)
        self.assertFalse(any(c[0] == "systemctl" for c in self.calls))
