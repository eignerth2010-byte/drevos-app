"""Expiring capabilities and full-access command authorization with test jobs only."""
import asyncio
import json
import unittest
from drevos_maintenance.protocol import credentials, make_code, open_packet, seal
from drevos_maintenance.session import Session


class CodeTests(unittest.TestCase):
    def test_code_round_trip_expiry_and_separation_from_normal_pairing(self):
        code = make_code(900, now=1800000000, seed=bytes(range(16)))
        a = credentials(code, now=1800000001)
        self.assertEqual(len(a["room"]), 32)
        self.assertEqual(len(a["auth"]), 64)
        self.assertNotEqual(a["key"], a["auth"])
        self.assertEqual(a, credentials(code.lower().replace("-", " "), now=1800000001))
        with self.assertRaises(ValueError):
            credentials(code, now=1800000900)
        with self.assertRaises(ValueError):
            credentials(code, now=1790000000)
        for duration in (True, 0, 3600):
            with self.assertRaises(ValueError):
                make_code(duration)

    def test_authenticated_packets_reject_wrong_room_direction_and_tampering(self):
        keys = credentials(make_code(now=1800000000), now=1800000000)
        packet = seal(keys["key"], keys["room"], "app-to-pi", {"x": "lesen/schreiben"})
        self.assertEqual(open_packet(keys["key"], keys["room"], "app-to-pi", packet)["x"], "lesen/schreiben")
        for room, direction in [("a" * 32, "app-to-pi"), (keys["room"], "pi-to-app")]:
            with self.assertRaises(Exception):
                open_packet(keys["key"], room, direction, packet)
        data = json.loads(packet)
        data["c"] = ("B" if data["c"][0] == "A" else "A") + data["c"][1:]
        with self.assertRaises(Exception):
            open_packet(keys["key"], keys["room"], "app-to-pi", json.dumps(data))


class FakeJob:
    def __init__(self, command, timeout):
        self.command, self.timeout = command, timeout
        self.id = "e" * 32
        self.done = False
        self.task = None

    async def run(self):
        await asyncio.Event().wait()

    async def cancel(self):
        self.done = True
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    def snapshot(self, cursor):
        return {"job": self.id, "done": self.done, "cursor": 0, "output": "fixture"}


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.wall = 1800000000
        self.tick = 0
        self.session = Session(clock=lambda: self.wall, monotonic=lambda: self.tick, job_factory=FakeJob)
        self.count = 0

    async def asyncTearDown(self):
        await self.session.close()

    async def request(self, kind, **values):
        self.count += 1
        message = {"type": kind, "client": "a" * 32, "id": f"{self.count:032x}", "boot": self.session.boot, **values}
        return await self.session.handle(message, {"name": "Synthetic Pi"})

    async def test_access_needs_claim_and_bound_client(self):
        self.assertFalse((await self.request("prepare", command="printf test"))["ok"])
        self.assertTrue((await self.request("hello"))["ok"])
        self.assertFalse((await self.request("hello", client="b" * 32))["ok"])
        self.assertFalse((await self.request("status", boot="c" * 32))["ok"])

    async def test_a_single_owner_grant_allows_writes_without_further_owner_prompts(self):
        await self.request("hello")
        prepared = await self.request("prepare", command="printf fixture > /tmp/fixture", timeout=60)
        ticket = prepared["result"]["ticket"]
        result = await self.request("execute", ticket=ticket)
        self.assertTrue(result["ok"])
        self.assertFalse((await self.request("execute", ticket=ticket))["ok"])
        self.assertEqual(self.session.jobs[result["result"]["job"]].command, "printf fixture > /tmp/fixture")

    async def test_expired_ticket_replay_and_busy_execution_are_rejected(self):
        await self.request("hello")
        ticket = (await self.request("prepare", command="fixture"))["result"]["ticket"]
        self.tick = 9
        self.assertFalse((await self.request("execute", ticket=ticket))["ok"])
        message = {"type": "status", "client": "a" * 32, "id": "f" * 32, "boot": self.session.boot}
        self.assertTrue((await self.session.handle(message, {}))["ok"])
        self.assertFalse((await self.session.handle(message, {}))["ok"])

    async def test_clock_rollback_cannot_extend_access_and_close_cancels_jobs(self):
        await self.request("hello")
        ticket = (await self.request("prepare", command="fixture"))["result"]["ticket"]
        result = await self.request("execute", ticket=ticket)
        job = self.session.jobs[result["result"]["job"]]
        self.wall -= 86400
        self.tick = 901
        self.assertFalse(self.session.alive)
        self.assertFalse((await self.request("status"))["ok"])
        await self.session.close()
        self.assertTrue(job.done)
        self.assertEqual(self.session.code, "")
        self.assertEqual(self.session.credentials, {})

    async def test_oversized_commands_and_unknown_operations_do_not_start_jobs(self):
        await self.request("hello")
        for values in ({"command": "x" * 4097}, {"command": "echo x", "timeout": True}):
            self.assertFalse((await self.request("prepare", **values))["ok"])
        self.assertFalse((await self.request("arbitrary-new-action"))["ok"])
        self.assertEqual(self.session.jobs, {})
