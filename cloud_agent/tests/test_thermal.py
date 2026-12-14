"""Encrypted client -> cloud actor -> loopback authenticated gateway, no PLC."""
import asyncio
import threading
import unittest
from unittest.mock import patch

from drevos_cloud.agent import Agent, LocalGateway
from drevos_cloud.protocol import Tickets, open_packet, seal, validate_command
from drevos_gateway.server import Gateway, Server


CONFIG = {"token": "test-only-" + "x" * 40, "profile": "drevos_fx3u_v1",
          "id": "fixture_gateway_thermal", "serial_port": "FAKE", "allow_control": True}
EXTENDED = {"action": "mode", "mode": "extended", "model": "smart50",
            "sealConfirmed": True, "manufacturerConditionsConfirmed": True}


class ThermalProtocolTests(unittest.TestCase):
    def test_command_syntax_accepts_150_only_with_bounded_thermal_token(self):
        authorization = "ab" * 16
        self.assertEqual(validate_command({"name": "kammertemperatur_soll", "value": "150",
                                           "thermalAuthorization": authorization})["value"], "150")
        for change in ({"value": "151"}, {"value": "150.5"}, {"thermalAuthorization": None},
                       {"thermalAuthorization": "x" * 33}, {"extra": True},
                       {"name": "kerntemperatur_ziel", "value": "115"},
                       {"name": "heizelement", "value": "OFF"}):
            command = {"name": "kammertemperatur_soll", "value": "150", "thermalAuthorization": authorization}
            with self.assertRaises(ValueError):
                validate_command({**command, **change})
        with self.assertRaises(ValueError):
            validate_command({"name": "kammertemperatur_soll", "value": "150"})

    def test_thermal_transport_ticket_is_immutable_single_use_client_bound_and_expires(self):
        clock = [100.0]
        tickets = Tickets(lambda: clock[0])
        message = {"client": "01" * 16, "boot": tickets.boot, "payload": EXTENDED.copy()}
        prepared = tickets.prepare_thermal(message)
        message["payload"]["model"] = "smart20"
        consumed = tickets.consume_thermal({**message, **prepared})
        self.assertEqual(consumed["model"], "smart50")
        with self.assertRaises(PermissionError):
            tickets.consume_thermal({**message, **prepared})
        prepared = tickets.prepare_thermal(message)
        with self.assertRaises(PermissionError):
            tickets.consume_thermal({**message, **prepared, "client": "03" * 16})
        prepared = tickets.prepare_thermal(message)
        clock[0] += 9
        with self.assertRaises(PermissionError):
            tickets.consume_thermal({**message, **prepared})
        with self.assertRaises(PermissionError):
            tickets.prepare_thermal({**message, "boot": "old"})


class ThermalEndToEndTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.state = {"available": True, "controls_available": True, "automatik": False,
                      "fahrenheit": False, "kammertemperatur_soll_raw": 500,
                      "heizung_freigabe": False, "rauch_freigabe": False, "timer_laeuft": False}
        self.gateway = Gateway(CONFIG.copy())
        self.http = Server(("127.0.0.1", 0), self.gateway)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        local = LocalGateway({"gateway_url": f"http://127.0.0.1:{self.http.server_port}",
                              "gateway_token": CONFIG["token"]})
        self.agent = Agent({"gateway_id": CONFIG["id"]}, local)
        self.read_patch = patch.object(self.gateway, "_read", side_effect=lambda: self.state.copy())
        self.read_patch.start()
        self.calls = []
        def apply(port, name, value, **permissions):
            self.calls.append((name, value, permissions))
            if name == "kammertemperatur_soll":
                self.state["kammertemperatur_soll_raw"] = int(value) * 10
            if name == "heizelement":
                self.state["heizung_freigabe"] = value == "ON"
        self.apply_patch = patch("drevos_gateway.server.apply_command", side_effect=apply)
        self.apply_patch.start()
        self.next_id = 1

    async def asyncTearDown(self):
        await asyncio.to_thread(self.http.shutdown)
        self.http.server_close()
        self.thread.join()
        self.read_patch.stop()
        self.apply_patch.stop()

    async def message(self, kind, client="01" * 16, **fields):
        self.next_id += 1
        message = {"type": kind, "client": client, "id": f"{self.next_id:032x}",
                   "boot": self.agent.tickets.boot, **fields}
        # Exercise the same encrypted envelopes used by the relay in both directions.
        key, room = "02" * 32, "03" * 16
        incoming = open_packet(key, room, "app-to-pi", seal(key, room, "app-to-pi", message))
        response = await self.agent.handle(incoming)
        return open_packet(key, room, "pi-to-app", seal(key, room, "pi-to-app", response))

    async def thermal(self, payload, client="01" * 16):
        prepared = await self.message("thermal-prepare", client, payload=payload)
        self.assertTrue(prepared["ok"], prepared)
        return await self.message("thermal-execute", client, ticket=prepared["result"]["ticket"])

    async def command(self, command, client="01" * 16):
        prepared = await self.message("prepare", client, command=command)
        self.assertTrue(prepared["ok"], prepared)
        return await self.message("execute", client, command=command, ticket=prepared["result"]["ticket"])

    async def authorization(self, command):
        prepared = await self.thermal({"action": "prepare", **command})
        self.assertTrue(prepared["ok"], prepared)
        ticket = prepared["result"]["ticket"]
        self.assertTrue((await self.thermal({"action": "confirm", "ticket": ticket, "stage": 1}))["ok"])
        second = await self.thermal({"action": "confirm", "ticket": ticket, "stage": 2})
        self.assertTrue(second["ok"], second)
        return second["result"]["authorization"]

    async def test_real_http_cloud_old_clients_confirmations_mixed_clients_replay_and_downgrade(self):
        status = await self.message("read", resource="thermal")
        self.assertEqual(status["result"]["maxChamberC"], 120)
        self.assertTrue((await self.thermal(EXTENDED))["ok"])
        self.assertEqual(self.calls, [])
        for command in ({"name": "kammertemperatur_soll", "value": "80"},
                        {"name": "heizelement", "value": "ON"}):
            response = await self.command(command)
            self.assertFalse(response["ok"])
            self.assertEqual(response["error"], "permission")
        command = {"name": "kammertemperatur_soll", "value": "150"}
        prepare = await self.thermal({"action": "prepare", **command})
        ticket = prepare["result"]["ticket"]
        self.assertEqual(prepare["result"]["chamberTargetC"], 50)
        # Another paired client cannot advance a ticket it learns from a response.
        stolen = await self.thermal({"action": "confirm", "ticket": ticket, "stage": 1}, "04" * 16)
        self.assertFalse(stolen["ok"])
        self.assertTrue((await self.thermal({"action": "confirm", "ticket": ticket, "stage": 1}))["ok"])
        second = await self.thermal({"action": "confirm", "ticket": ticket, "stage": 2})
        authorization = second["result"]["authorization"]
        authorized_command = {**command, "thermalAuthorization": authorization}
        self.assertFalse((await self.command(authorized_command, "04" * 16))["ok"])
        self.assertTrue((await self.command(authorized_command))["ok"])
        self.assertFalse((await self.command(authorized_command))["ok"])
        self.assertEqual(self.state["kammertemperatur_soll_raw"], 1500)
        self.assertFalse(self.state["heizung_freigabe"])
        heat = {"name": "heizelement", "value": "ON"}
        heat_auth = await self.authorization(heat)
        self.assertTrue((await self.command({**heat, "thermalAuthorization": heat_auth}))["ok"])
        self.assertTrue(self.state["heizung_freigabe"])
        self.assertFalse((await self.thermal({"action": "mode", "mode": "standard"}))["ok"])
        # OFF is always free of added thermal confirmation, then lower target and exit.
        self.assertTrue((await self.command({"name": "heizelement", "value": "OFF"}))["ok"])
        self.assertFalse((await self.thermal({"action": "mode", "mode": "standard"}))["ok"])
        lower = {"name": "kammertemperatur_soll", "value": "120"}
        auth = await self.authorization(lower)
        self.assertTrue((await self.command({**lower, "thermalAuthorization": auth}))["ok"])
        self.assertTrue((await self.thermal({"action": "mode", "mode": "standard"}))["ok"])
        self.assertTrue((await self.command({"name": "kammertemperatur_soll", "value": "80"}))["ok"])
        self.assertEqual(len(self.calls), 5)

    async def test_changed_hmi_state_cannot_reuse_already_confirmed_command(self):
        self.assertTrue((await self.thermal(EXTENDED))["ok"])
        command = {"name": "heizelement", "value": "ON"}
        auth = await self.authorization(command)
        self.state["kammertemperatur_soll_raw"] = 1500
        self.assertFalse((await self.command({**command, "thermalAuthorization": auth}))["ok"])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
