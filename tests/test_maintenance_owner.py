"""Owner consent and measured register adoption, using only private temporary files."""
import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest

from drevos_maintenance.owner import Owner, FIELDS


class OwnerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "gateway.json"
        self.config = {"token": "test-" + "x" * 40, "id": "synthetic-gateway", "allow_control": False}
        self.path.write_text(json.dumps(self.config))
        self.display = 20
        self.busy = False
        self.reloads = []
        self.started = []

        def gateway(resource):
            if resource == "info":
                return {"id": self.config["id"]}
            if resource == "state":
                return {"available": True, "heizung_freigabe": self.busy,
                        "rauch_freigabe": False, "timer_laeuft": False, "automatik": False,
                        "kammertemperatur": -2.2, "kerntemperatur": 0}
            words = [0] * 20
            words[15] = round(self.display * 10)
            return {"id": self.config["id"], "first": 300, "words": words, "observedAt": time.time()}

        async def reload_mapping(mapping):
            self.reloads.append(mapping)

        self.owner = Owner(self.path, self.path.parent, gateway, reload_mapping, self.started.append)

    async def asyncTearDown(self):
        await self.owner.close()
        self.temp.cleanup()

    async def test_activation_requires_explicit_grant_and_stop_clears_the_code(self):
        with self.assertRaises(ValueError):
            await self.owner.handle({"action": "start"})
        result = await self.owner.handle({"action": "start", "grant": "full-system-access"})
        self.assertTrue(result["active"])
        self.assertTrue(self.started)
        stopped = await self.owner.handle({"action": "stop"})
        self.assertFalse(stopped["active"])
        self.assertIsNone(stopped["code"])
        self.assertFalse(self.owner.authorized("wrong-token"))
        self.assertTrue(self.owner.authorized(self.config["token"]))

    async def test_report_uses_measured_values_without_changing_write_permission(self):
        snapshot = await self.owner.handle({"action": "verification-read"})
        checks = {key: {"status": "unknown"} for key in FIELDS}
        checks["kerntemperatur"] = {"status": "different", "display": "52,5"}
        result = await self.owner.handle({"action": "verification-save", "snapshot": snapshot["id"], "checks": checks})
        self.assertFalse(result["controlPermissionChanged"])
        report = await self.owner.handle({"action": "verification-report"})
        self.assertEqual(report["report"]["items"]["kerntemperatur"]["observed"], 0)
        self.assertEqual(report["report"]["items"]["kerntemperatur"]["display"], "52,5")
        self.assertNotIn(self.config["token"], json.dumps(report))
        self.assertFalse(json.loads(self.path.read_text())["allow_control"])

    async def test_unique_changed_readings_are_adopted_without_writing_the_plc(self):
        search = (await self.owner.handle({"action": "search-start", "channel": "core"}))["search"]
        for value in (20, 52.5, 41.2):
            self.display = value
            result = await self.owner.handle({"action": "search-sample", "search": search, "display": str(value), "adopt": True})
        self.assertTrue(result["adopted"])
        saved = json.loads(self.path.read_text())
        self.assertEqual(saved["temperature_registers"], {"chamber": 311, "core": 315})
        self.assertEqual(saved["token"], self.config["token"])
        self.assertFalse(saved["allow_control"])
        self.assertEqual(self.reloads, [{"chamber": 311, "core": 315}])

    async def test_active_oven_keeps_mapping_pending(self):
        self.busy = True
        search = (await self.owner.handle({"action": "search-start", "channel": "core"}))["search"]
        for value in (20, 52.5, 41.2):
            self.display = value
            result = await self.owner.handle({"action": "search-sample", "search": search, "display": str(value), "adopt": True})
        self.assertFalse(result["adopted"])
        self.assertEqual(result["adoptError"], "oven_not_idle")
        self.assertNotIn("temperature_registers", json.loads(self.path.read_text()))

    async def test_revoke_does_not_wait_for_a_slow_diagnostic(self):
        await self.owner.handle({"action": "start", "grant": "full-system-access"})
        await self.owner.lock.acquire()
        try:
            result = await asyncio.wait_for(self.owner.handle({"action": "stop"}), .2)
            self.assertFalse(result["active"])
        finally:
            self.owner.lock.release()

    async def test_failed_hot_reload_restores_the_original_private_configuration(self):
        async def fail(mapping):
            raise OSError("fixture reload unavailable")
        self.owner.restart = fail
        search = (await self.owner.handle({"action":"search-start","channel":"core"}))["search"]
        for value in (20, 52.5):
            self.display = value
            await self.owner.handle({"action":"search-sample","search":search,"display":str(value),"adopt":True})
        self.display = 41.2
        with self.assertRaises(OSError):
            await self.owner.handle({"action":"search-sample","search":search,"display":"41.2","adopt":True})
        self.assertEqual(json.loads(self.path.read_text()), self.config)

    async def test_swapped_channels_need_both_independent_proofs_before_adoption(self):
        register = [311]
        original = self.owner.gateway
        def gateway(resource):
            value = original(resource)
            if resource == "diagnostics/registers":
                value["words"] = [0] * 20
                value["words"][register[0]-300] = round(self.display * 10)
            return value
        self.owner.gateway = gateway
        for channel, address in (("core",311),("chamber",312)):
            register[0] = address
            search = (await self.owner.handle({"action":"search-start","channel":channel}))["search"]
            for value in (20,52.5,41.2):
                self.display = value
                result = await self.owner.handle({"action":"search-sample","search":search,"display":str(value),"adopt":True})
            if channel == "core":
                self.assertEqual(result["adoptError"],"channel_conflict")
                self.assertNotIn("temperature_registers",json.loads(self.path.read_text()))
        self.assertTrue(result["adopted"])
        self.assertEqual(json.loads(self.path.read_text())["temperature_registers"],{"chamber":312,"core":311})
