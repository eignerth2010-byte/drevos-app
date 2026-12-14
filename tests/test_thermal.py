"""Temperature permissions and confirmations with no device or real serial port."""
import json
import unittest
from unittest.mock import Mock, patch

from drevos_gateway import controls, server
from drevos_gateway.thermal import ThermalMode
from tests.test_controls import Port
from tests import test_gateway

CONFIG = test_gateway.CONFIG


EXTENDED = {"action": "mode", "mode": "extended", "model": "smart50",
            "sealConfirmed": True, "manufacturerConditionsConfirmed": True}


def state(**changes):
    result = {"available": True, "controls_available": True, "automatik": False,
              "fahrenheit": False, "kammertemperatur_soll_raw": 500,
              "heizung_freigabe": False, "rauch_freigabe": False, "timer_laeuft": False}
    result.update(changes)
    return result


class ThermalTests(unittest.TestCase):
    def setUp(self):
        self.clock = [100.0]
        self.thermal = ThermalMode("test-gateway", lambda: self.clock[0])
        self.before = state()

    def enter(self):
        return self.thermal.request(EXTENDED.copy(), self.before)

    def prepare(self, name="kammertemperatur_soll", value="150"):
        return self.thermal.request({"action": "prepare", "name": name, "value": value}, self.before)["ticket"]

    def confirm(self, ticket, step, before=None):
        return self.thermal.request({"action": "confirm", "ticket": ticket, "stage": step}, before or self.before)

    def authorize(self, name="kammertemperatur_soll", value="150"):
        ticket = self.prepare(name, value)
        self.confirm(ticket, 1)
        return self.confirm(ticket, 2)["authorization"]

    def test_default_and_restart_are_standard_without_persistent_enable(self):
        self.assertEqual(self.thermal.status()["maxChamberC"], 120)
        self.enter()
        self.assertEqual(self.thermal.status()["maxChamberC"], 150)
        restarted = ThermalMode("test-gateway")
        self.assertEqual(restarted.mode, "standard")
        self.assertNotEqual(restarted.revision, self.thermal.revision)

    def test_only_supported_models_and_explicit_boolean_acknowledgements(self):
        for model in ("smart20", "smart30", "smart50"):
            self.thermal.request({**EXTENDED, "model": model}, self.before)
        for change in ({"model": "smart70"}, {"model": None}, {"sealConfirmed": 1},
                       {"sealConfirmed": False}, {"manufacturerConditionsConfirmed": "true"},
                       {"extra": True}):
            with self.assertRaises(ValueError):
                self.thermal.request({**EXTENDED, **change}, self.before)

    def test_mode_change_requires_fresh_manual_celsius_controls_and_heat_off(self):
        for changes in ({"available": False}, {"controls_available": False}, {"automatik": True},
                        {"fahrenheit": True}, {"heizung_freigabe": True},
                        {"kammertemperatur_soll_raw": 1501}):
            with self.assertRaises(PermissionError):
                self.thermal.request(EXTENDED, state(**changes))
        self.enter()
        for changes in ({"heizung_freigabe": True}, {"kammertemperatur_soll_raw": 1500}):
            with self.assertRaises(PermissionError):
                self.thermal.request({"action": "mode", "mode": "standard"}, state(**changes))
        self.assertEqual(self.thermal.mode, "extended")
        self.thermal.request({"action": "mode", "mode": "standard"}, state(kammertemperatur_soll_raw=1200))
        self.assertEqual(self.thermal.mode, "standard")

    def test_standard_mode_has_no_added_confirmations(self):
        self.assertEqual(self.thermal.authorize("kammertemperatur_soll", "120", None, self.before), 120)
        self.assertEqual(self.thermal.authorize("heizelement", "ON", None, self.before), 120)
        with self.assertRaises(PermissionError):
            self.prepare()

    def test_every_extended_chamber_value_and_heat_on_requires_two_confirmations(self):
        self.enter()
        for name, value in (("kammertemperatur_soll", "0"), ("kammertemperatur_soll", "80"),
                            ("kammertemperatur_soll", "150"), ("heizelement", "ON")):
            with self.assertRaises(PermissionError):
                self.thermal.authorize(name, value, None, self.before)
            authorization = self.authorize(name, value)
            self.assertEqual(self.thermal.authorize(name, value, authorization, self.before), 150)
            with self.assertRaises(PermissionError):
                self.thermal.authorize(name, value, authorization, self.before)

    def test_off_and_other_controls_remain_usable_without_confirmation(self):
        self.enter()
        for name, value in (("heizelement", "OFF"), ("luefter", "ON"),
                            ("kerntemperatur_ziel", "115"), ("rauch_soll", "40")):
            self.assertEqual(self.thermal.authorize(name, value, None, self.before), 120)

    def test_confirmation_cannot_skip_repeat_or_use_boolean_stage(self):
        self.enter()
        for step in (0, 2, True, "1", 3):
            ticket = self.prepare()
            with self.assertRaises(PermissionError):
                self.confirm(ticket, step)
        ticket = self.prepare()
        self.confirm(ticket, 1)
        with self.assertRaises(PermissionError):
            self.confirm(ticket, 1)

    def test_command_mismatch_consumes_authorization_without_dispatch(self):
        self.enter()
        authorization = self.authorize()
        with self.assertRaises(PermissionError):
            self.thermal.authorize("heizelement", "ON", authorization, self.before)
        with self.assertRaises(PermissionError):
            self.thermal.authorize("kammertemperatur_soll", "150", authorization, self.before)

    def test_changed_target_heat_or_control_state_refuses_confirmation_and_execution(self):
        self.enter()
        for changes in ({"kammertemperatur_soll_raw": 600}, {"heizung_freigabe": True},
                        {"automatik": True}, {"fahrenheit": True}, {"controls_available": False}):
            ticket = self.prepare()
            with self.assertRaises(PermissionError):
                self.confirm(ticket, 1, state(**changes))
            authorization = self.authorize()
            with self.assertRaises(PermissionError):
                self.thermal.authorize("kammertemperatur_soll", "150", authorization, state(**changes))

    def test_live_temperature_and_elapsed_time_drift_do_not_invalidate_confirmation(self):
        self.enter()
        ticket = self.prepare()
        self.confirm(ticket, 1, state(kammertemperatur=80.2, timer_verstrichen_s=26))
        authorization = self.confirm(ticket, 2, state(kammertemperatur=80.5, timer_verstrichen_s=30))["authorization"]
        self.assertEqual(self.thermal.authorize("kammertemperatur_soll", "150", authorization,
                                             state(kammertemperatur=81, timer_verstrichen_s=35)), 150)

    def test_expiry_mode_change_and_gateway_identity_invalidate_tokens(self):
        self.enter()
        ticket = self.prepare()
        self.clock[0] += 121
        with self.assertRaises(PermissionError):
            self.confirm(ticket, 1)
        authorization = self.authorize()
        self.clock[0] += 16
        with self.assertRaises(PermissionError):
            self.thermal.authorize("kammertemperatur_soll", "150", authorization, self.before)
        authorization = self.authorize()
        self.enter()
        with self.assertRaises(PermissionError):
            self.thermal.authorize("kammertemperatur_soll", "150", authorization, self.before)
        authorization = self.authorize()
        self.thermal.gateway_id = "other-gateway"
        with self.assertRaises(PermissionError):
            self.thermal.authorize("kammertemperatur_soll", "150", authorization, self.before)

    def test_out_of_range_fractional_injection_and_unrelated_commands_rejected(self):
        self.enter()
        for name, value in (("kammertemperatur_soll", "151"), ("kammertemperatur_soll", "150.5"),
                            ("kammertemperatur_soll", "NaN"), ("Y001", "ON"), ("heizelement", "OFF")):
            with self.assertRaises(ValueError):
                self.prepare(name, value)
        for value in (None, [], {}, "bad", "x" * 1024):
            with self.assertRaises(ValueError):
                self.confirm(value, 1)

    def test_pending_memory_is_bounded(self):
        self.enter()
        for _ in range(16):
            self.prepare()
        with self.assertRaises(PermissionError):
            self.prepare()
        self.clock[0] += 121
        self.prepare()


class ThermalControlTests(unittest.TestCase):
    def test_default_low_level_guards_are_still_120_and_115(self):
        port = Port()
        for operation in (lambda: controls.parse_number("kammertemperatur_soll", "150"),
                          lambda: controls.set_number(port, "kammertemperatur_soll", 150),
                          lambda: controls._write_word(port, 500, 1500),
                          lambda: controls.parse_number("kerntemperatur_ziel", "116", chamber_max=150)):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(port.frames, [])

    def test_extended_target_writes_only_D500_and_does_not_start_heat(self):
        port = Port()
        before = state()
        after = state(kammertemperatur_soll_raw=1500)
        with patch.object(controls, "read_controls", side_effect=[before, after]), patch.object(controls.time, "sleep"):
            controls.set_number(port, "kammertemperatur_soll", 150, chamber_max=150,
                                expected_thermal_state=before)
        self.assertEqual(len(port.frames), 1)
        self.assertTrue(port.frames[0].startswith(b"\x02113E802DC05"))

    def test_extended_heat_start_only_confirmed_request_bit_and_separate_from_setpoint(self):
        port = Port()
        before = state(kammertemperatur_soll_raw=1500)
        after = {**before, "heizung_freigabe": True}
        with patch.object(controls, "read_controls", side_effect=[before, after]), patch.object(controls.time, "sleep"):
            controls.set_switch(port, "heizelement", True, chamber_max=150, expected_thermal_state=before)
        self.assertEqual(port.frames, [b"\x0270608\x0308"])

    def test_second_low_level_read_rejects_changed_target_before_heat_request(self):
        port = Port()
        before = state(kammertemperatur_soll_raw=1400)
        with patch.object(controls, "read_controls", return_value=state(kammertemperatur_soll_raw=1500)):
            with self.assertRaises(PermissionError):
                controls.set_switch(port, "heizelement", True, chamber_max=150, expected_thermal_state=before)
        self.assertEqual(port.frames, [])


class ThermalGatewayTests(unittest.TestCase):
    def setUp(self):
        self.gateway = server.Gateway(CONFIG.copy())
        self.before = state()
        self.read = patch.object(self.gateway, "_read", return_value=self.before)
        self.read.start()
        self.addCleanup(self.read.stop)

    def authorize(self, name="kammertemperatur_soll", value="150"):
        ticket = self.gateway.thermal({"action": "prepare", "name": name, "value": value})["ticket"]
        self.gateway.thermal({"action": "confirm", "ticket": ticket, "stage": 1})
        return self.gateway.thermal({"action": "confirm", "ticket": ticket, "stage": 2})["authorization"]

    def test_mode_changes_never_write_plc_and_old_clients_are_blocked(self):
        with patch.object(server, "apply_command") as apply:
            self.gateway.thermal(EXTENDED)
            for name, value in (("kammertemperatur_soll", "80"), ("kammertemperatur_soll", "150"), ("heizelement", "ON")):
                with self.assertRaises(PermissionError):
                    self.gateway.command(name, value)
            apply.assert_not_called()
            self.gateway.command("heizelement", "OFF")
            apply.assert_called_once_with(None, "heizelement", "OFF")

    def test_two_confirmations_allow_only_one_exact_command(self):
        self.gateway.thermal(EXTENDED)
        authorization = self.authorize()
        with patch.object(server, "apply_command") as apply:
            self.gateway.command("kammertemperatur_soll", "150", authorization)
            apply.assert_called_once_with(None, "kammertemperatur_soll", "150", chamber_max=150,
                                          expected_thermal_state=self.before)
            with self.assertRaises(PermissionError):
                self.gateway.command("kammertemperatur_soll", "150", authorization)

    def test_uncertain_write_consumes_authorization_without_retry(self):
        self.gateway.thermal(EXTENDED)
        authorization = self.authorize()
        self.gateway.port = Mock()
        with patch.object(server, "apply_command", side_effect=RuntimeError) as apply:
            with self.assertRaises(ConnectionError):
                self.gateway.command("kammertemperatur_soll", "150", authorization)
            with self.assertRaises(PermissionError):
                self.gateway.command("kammertemperatur_soll", "150", authorization)
            self.assertEqual(apply.call_count, 1)

    def test_busy_mode_actions_do_not_queue(self):
        self.gateway.lock.acquire()
        try:
            with self.assertRaises(PermissionError):
                self.gateway.thermal(EXTENDED)
        finally:
            self.gateway.lock.release()


class ThermalHTTPTests(test_gateway.HTTPTests):
    def test_thermal_endpoint_auth_validation_and_status(self):
        headers = {"Authorization": "Bearer " + CONFIG["token"], "Content-Type": "application/json"}
        self.assertEqual(self.request("GET", "/api/v1/thermal")[0], 401)
        code, result = self.request("GET", "/api/v1/thermal", **headers)
        self.assertEqual(code, 200)
        self.assertEqual(result["maxChamberC"], 120)
        with patch.object(self.gateway, "_read", return_value=state()), patch.object(server, "apply_command") as apply:
            self.assertEqual(self.request("POST", "/api/v1/thermal", json.dumps(EXTENDED), **headers)[0], 200)
            for body in ("[]", "{}", json.dumps({**EXTENDED, "extra": True}), "x" * 1025):
                self.assertEqual(self.request("POST", "/api/v1/thermal", body, **headers)[0], 400)
            apply.assert_not_called()

    def test_http_extended_old_client_refusal_and_two_stage_execution(self):
        headers = {"Authorization": "Bearer " + CONFIG["token"], "Content-Type": "application/json"}
        def post(path, payload):
            code, result = self.request("POST", "/api/v1/" + path, json.dumps(payload), **headers)
            return code, result
        with patch.object(self.gateway, "_read", return_value=state()), patch.object(server, "apply_command") as apply:
            post("thermal", EXTENDED)
            command = {"name": "kammertemperatur_soll", "value": "150"}
            self.assertEqual(post("command", command)[0], 409)
            code, result = post("thermal", {"action": "prepare", **command})
            self.assertEqual(code, 200)
            ticket = result["ticket"]
            self.assertEqual(post("thermal", {"action": "confirm", "ticket": ticket, "stage": 1})[0], 200)
            code, result = post("thermal", {"action": "confirm", "ticket": ticket, "stage": 2})
            command["thermalAuthorization"] = result["authorization"]
            self.assertEqual(post("command", command)[0], 200)
            self.assertEqual(post("command", command)[0], 409)
            self.assertEqual(apply.call_count, 1)
            self.assertEqual(post("command", {"name": "heizelement", "value": "ON", "thermalAuthorization": None})[0], 400)


if __name__ == "__main__":
    unittest.main()
