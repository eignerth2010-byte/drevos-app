"""Authenticated LAN API, serialized serial access, and bounded commands."""
import argparse
import hmac
import json
import logging
import os
from pathlib import Path
import re
import signal
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import serial
from . import __version__
from .controls import apply_command, read_controls, SWITCHES, NUMBERS
from .protocol import read_bytes, read_temperature_block
from .verification import validate_mapping
from .maintenance import request as maintenance_request
from .thermal import ThermalMode

LOG = logging.getLogger(__name__)
PROFILE = "drevos_fx3u_v1"


class Gateway:
    def __init__(self, config, serial_factory=serial.Serial):
        token = config.get("token", "")
        if not isinstance(token, str) or len(token) < 32:
            raise ValueError("Generate a token of at least 32 characters")
        if config.get("profile") != PROFILE:
            raise ValueError("Unsupported PLC profile")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{8,64}", config.get("id", "")):
            raise ValueError("Invalid stable gateway ID")
        self.config = config
        self.factory = serial_factory
        self.lock = threading.Lock()
        self.port = None
        self.cached = None
        self.cached_at = 0
        self.shutting_down = False
        self.thermal_mode = ThermalMode(config["id"])
        self.temperature_registers = validate_mapping(config.get("temperature_registers", {"chamber": 311, "core": 312}))

    def info(self):
        return {"id": self.config["id"], "name": self.config.get("name", "Drevos"),
                "version": __version__, "api_version": 1, "profile": PROFILE,
                "controls_enabled": self.config.get("allow_control") is True,
                "temperature_registers": self.temperature_registers.copy(),
                "diagnostics_version": 1, "thermal_version": 1}

    def _read(self):
        try:
            if self.port is None:
                self.port = self.factory(self.config["serial_port"], 38400, bytesize=7,
                                         parity="E", stopbits=1, timeout=1,
                                         write_timeout=1, exclusive=True)
            if self.temperature_registers == {"chamber": 311, "core": 312}:
                chamber, core = struct.unpack("<2h", read_bytes(self.port, 0x126E, 4))
            else:
                words = struct.unpack("<20h", read_temperature_block(self.port))
                chamber = words[self.temperature_registers["chamber"] - 300]
                core = words[self.temperature_registers["core"] - 300]
            values = read_controls(self.port)
            if not 0 <= values["rauch_soll"] <= 100:
                raise ValueError("Invalid smoke reading")
            values.update(kammertemperatur=chamber / 10, kerntemperatur=core / 10,
                          raucheinstellung=values["rauch_soll"], available=True)
            values["controls_available"] = bool(self.config.get("allow_control") is True
                                               and not values["automatik"]
                                               and not values["fahrenheit"])
            values.pop("M15", None)
            values.update(self.thermal_mode.state_fields())
            self.cached, self.cached_at = values, time.monotonic()
            return values.copy()
        except (OSError, ValueError, RuntimeError, serial.SerialException):
            if self.port is not None:
                self.port.close()
                self.port = None
            self.cached = {"available": False, "controls_available": False, **self.thermal_mode.state_fields()}
            self.thermal_mode.clear_tickets()
            self.cached_at = time.monotonic()
            return self.cached.copy()

    def state(self):
        with self.lock:
            if self.shutting_down:
                return {"available": False, "controls_available": False, **self.thermal_mode.state_fields()}
            if self.cached is not None and time.monotonic() - self.cached_at < 1:
                return {**self.cached, **self.thermal_mode.state_fields()}
            return {**self._read(), **self.thermal_mode.state_fields()}

    def thermal(self, payload=None):
        if not self.lock.acquire(blocking=False):
            raise PermissionError("Gateway busy; refresh before trying again")
        try:
            if self.shutting_down:
                raise PermissionError("Gateway shutting down")
            if payload is None:
                return self.thermal_mode.status()
            result = self.thermal_mode.request(payload, self._read())
            self.cached = None
            return result
        finally:
            self.lock.release()

    def temperature_snapshot(self):
        if not self.lock.acquire(blocking=False):
            raise PermissionError("Gateway busy; retry the read later")
        try:
            if self.shutting_down:
                raise PermissionError("Gateway shutting down")
            if self.port is None:
                self.port = self.factory(self.config["serial_port"], 38400, bytesize=7,
                                         parity="E", stopbits=1, timeout=1,
                                         write_timeout=1, exclusive=True)
            words = struct.unpack("<20h", read_temperature_block(self.port))
            return {"first": 300, "words": list(words), "observedAt": time.time(),
                    "id": self.config["id"], "scale": 10}
        except (OSError, ValueError, RuntimeError, serial.SerialException):
            if self.port is not None:
                self.port.close()
                self.port = None
            raise ConnectionError("Diagnostic read unavailable") from None
        finally:
            self.lock.release()

    def reload_temperature_mapping(self, mapping):
        mapping = validate_mapping(mapping)
        if not self.lock.acquire(blocking=False):
            raise PermissionError("Gateway busy")
        try:
            self.temperature_registers = mapping
            self.config["temperature_registers"] = mapping.copy()
            self.cached = None
            return {"temperatureRegisters": mapping, "controlPermissionChanged": False}
        finally:
            self.lock.release()

    def command(self, name, value, thermal_authorization=None):
        if name not in {*SWITCHES, *NUMBERS, "timer_reset", "shutdown"}:
            raise ValueError("Unknown command")
        # A busy serial actor refuses writes immediately; it never queues them.
        if not self.lock.acquire(blocking=False):
            raise PermissionError("Gateway busy; refresh before trying again")
        try:
            if self.shutting_down:
                raise PermissionError("Gateway shutting down")
            state = self._read()
            if not state["available"]:
                raise ConnectionError("PLC unavailable")
            if not state["controls_available"]:
                raise PermissionError("Controls disabled or automatic/Fahrenheit mode active")
            chamber_max = self.thermal_mode.authorize(name, value, thermal_authorization, state)
            if name == "shutdown":
                if value != "SHUTDOWN":
                    raise ValueError("Invalid shutdown payload")
                if state["heizung_freigabe"] or state["rauch_freigabe"] or state["timer_laeuft"]:
                    raise PermissionError("Stop heat, smoke and timer before shutting down the Pi")
                Path("/run/drevos-native/shutdown.request").touch(exist_ok=False)
                self.shutting_down = True
                return {"available": False, "controls_available": False, **self.thermal_mode.state_fields()}
            if not isinstance(value, str) or len(value) > 16:
                raise ValueError("Invalid command value")
            try:
                if chamber_max == 150:
                    apply_command(self.port, name, value, chamber_max=150, expected_thermal_state=state)
                else:
                    apply_command(self.port, name, value)
                # Re-read instead of exposing optimistic control states.
                self.cached = None
                return self._read()
            except (OSError, RuntimeError, serial.SerialException):
                self.thermal_mode.clear_tickets()
                if self.port is not None:
                    self.port.close()
                    self.port = None
                self.cached = None
                raise ConnectionError("Command outcome uncertain; refresh state before retrying") from None

        finally:
            self.lock.release()

    def close(self):
        with self.lock:
            if self.port is not None:
                self.port.close()
                self.port = None


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, address, gateway):
        self.gateway = gateway
        super().__init__(address, Handler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address


class Handler(BaseHTTPRequestHandler):
    server_version = "DrevosGateway/" + __version__

    def log_message(self, fmt, *args):
        # Do not log URLs, headers, tokens or command bodies.
        pass

    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        expected = "Bearer " + self.server.gateway.config["token"]
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode("utf-8"), expected.encode("utf-8")):
            self.reply(401, {"error": "unauthorized"})
            return False
        if self.headers.get("Origin"):
            self.reply(403, {"error": "browser_origin_not_allowed"})
            return False
        return True

    def do_GET(self):
        if not self.authorized():
            return
        gateway = self.server.gateway
        if self.path == "/api/v1/info":
            self.reply(200, gateway.info())
        elif self.path == "/api/v1/state":
            self.reply(200, gateway.state())
        elif self.path == "/api/v1/thermal":
            try:
                self.reply(200, gateway.thermal())
            except PermissionError as error:
                self.reply(409, {"error": str(error)})
        elif self.path == "/api/v1/diagnostics/registers":
            try:
                self.reply(200, gateway.temperature_snapshot())
            except PermissionError:
                self.reply(409, {"error": "busy"})
            except ConnectionError:
                self.reply(503, {"error": "diagnostics_unavailable"})
        elif self.path == "/api/v1/maintenance":
            try:
                self.reply(200, maintenance_request(gateway.config["token"], {"action": "status"}))
            except ValueError:
                self.reply(503, {"error": "maintenance_unavailable"})
        else:
            self.reply(404, {"error": "not_found"})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path == "/api/v1/thermal":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid body")
                payload = json.loads(self.rfile.read(length))
                self.reply(200, self.server.gateway.thermal(payload))
            except PermissionError as error:
                self.reply(409, {"error": str(error)})
            except (ValueError, KeyError, TypeError):
                self.reply(400, {"error": "invalid_thermal_request"})
            except (ConnectionError, OSError):
                self.reply(503, {"error": "thermal_state_unavailable"})
            return
        if self.path == "/api/v1/diagnostics/temperature-mapping":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 256 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid body")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict) or set(payload) != {"chamber", "core"}:
                    raise ValueError("Invalid mapping")
                self.reply(200, self.server.gateway.reload_temperature_mapping(payload))
            except PermissionError:
                self.reply(409, {"error": "busy"})
            except (ValueError, KeyError, TypeError):
                self.reply(400, {"error": "invalid_temperature_mapping"})
            return
        if self.path == "/api/v1/maintenance":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 7500 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid body")
                payload = json.loads(self.rfile.read(length))
                self.reply(200, maintenance_request(self.server.gateway.config["token"], payload))
            except (ValueError, KeyError, TypeError):
                self.reply(400, {"error": "invalid_maintenance_request"})
            except ConnectionError:
                self.reply(503, {"error": "maintenance_update_required"})
            return
        if self.path != "/api/v1/command":
            self.reply(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 256 or self.headers.get_content_type() != "application/json":
                raise ValueError("Invalid body")
            payload = json.loads(self.rfile.read(length))
            if (not isinstance(payload, dict)
                    or set(payload) not in ({"name", "value"}, {"name", "value", "thermalAuthorization"})):
                raise ValueError("Invalid payload")
            if "thermalAuthorization" in payload:
                ThermalMode._token(payload["thermalAuthorization"])
                result = self.server.gateway.command(payload["name"], payload["value"], payload["thermalAuthorization"])
            else:
                result = self.server.gateway.command(payload["name"], payload["value"])
            self.reply(200, result)
        except PermissionError as error:
            self.reply(409, {"error": str(error)})
        except (ValueError, TypeError, KeyError, TimeoutError):
            self.reply(400, {"error": "invalid_command"})
        except (ConnectionError, OSError):
            self.reply(503, {"error": "PLC unavailable or command outcome uncertain"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="/etc/drevos/gateway.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config_path = Path(args.config)
    if os.name == "posix" and config_path.stat().st_mode & 0o077:
        raise SystemExit("Gateway configuration must be readable only by its owner (chmod 600)")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    gateway = Gateway(config)
    server = Server((config.get("bind", "127.0.0.1"), int(config.get("port", 8756))), gateway)

    def stop(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOG.info("Drevos API %s started; profile %s; writes %s", __version__, PROFILE,
             config.get("allow_control") is True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        gateway.close()


if __name__ == "__main__":
    main()

