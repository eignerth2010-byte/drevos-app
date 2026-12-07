"""Real Linux process lifecycle, private temporary files only, no PLC connection."""
import asyncio
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest

from drevos_maintenance.session import CommandJob


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux process groups required")
class LinuxJobs(unittest.IsolatedAsyncioTestCase):
    async def test_real_file_write_output_is_drained_after_completion(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fixture.txt"
            code = f"from pathlib import Path; Path({str(path)!r}).write_text('repair fixture'); print('x'*4200)"
            job = CommandJob(shlex.quote(sys.executable) + " -c " + shlex.quote(code), 5)
            job.task = asyncio.create_task(job.run())
            await job.task
            self.assertEqual(path.read_text(), "repair fixture")
            output, cursor = "", 0
            while True:
                result = job.snapshot(cursor)
                output += result["output"]
                cursor = result["cursor"]
                if not result["hasMore"]:
                    break
            self.assertEqual(output, "x" * 4200 + "\n")
            self.assertEqual(job.exit_code, 0)

    async def test_timeout_stops_a_child_that_ignores_term_before_it_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "must-not-exist"
            code = f"import signal,time; from pathlib import Path; signal.signal(signal.SIGTERM,signal.SIG_IGN); print('ready',flush=True); time.sleep(3); Path({str(path)!r}).write_text('late')"
            job = CommandJob(shlex.quote(sys.executable) + " -c " + shlex.quote(code), .15)
            job.task = asyncio.create_task(job.run())
            await asyncio.wait_for(job.task, 3)
            await asyncio.sleep(3.1)
            self.assertFalse(path.exists())
            self.assertEqual(job.reason, "timeout")

    async def test_revocation_cancels_the_real_running_job(self):
        job = CommandJob("exec sleep 30", 30)
        job.task = asyncio.create_task(job.run())
        for _ in range(50):
            if job.process is not None:
                break
            await asyncio.sleep(.01)
        await asyncio.wait_for(job.cancel(), 2)
        self.assertTrue(job.done)
        self.assertEqual(job.reason, "cancelled")
        self.assertIsNotNone(job.process.returncode)

    async def test_unix_owner_socket_auth_and_revoke_without_network_or_plc(self):
        import json
        from drevos_maintenance.daemon import Daemon
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "gateway.json"
            token = "fixture-" + "x" * 40
            config.write_text(json.dumps({"token": token, "id": "synthetic-gateway"}))
            daemon = Daemon("https://relay.example", config, root, root / "owner.sock")
            daemon.owner.on_start = lambda session: None
            async def request(authorization, payload):
                reader, writer = await asyncio.open_unix_connection(str(root / "owner.sock"))
                writer.write(json.dumps({"authorization": authorization, "payload": payload}).encode() + b"\n")
                await writer.drain()
                result = json.loads(await reader.readline())
                writer.close()
                await writer.wait_closed()
                return result
            server = await asyncio.start_unix_server(daemon.control, str(root / "owner.sock"))
            try:
                self.assertEqual((await request("wrong", {"action": "start"}))["error"], "unauthorized")
                result = await request(token, {"action": "start", "grant": "full-system-access"})
                self.assertTrue(result["result"]["active"])
                self.assertFalse((await request(token, {"action": "stop"}))["result"]["active"])
                self.assertEqual(daemon.relay_tasks, set())
            finally:
                await daemon.owner.close()
                server.close()
                await server.wait_closed()
