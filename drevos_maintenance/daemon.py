"""Local owner control socket and explicitly activated outbound support connection."""
import asyncio
import contextlib
import grp
import json
import logging
import os
from pathlib import Path
import signal
import time
import urllib.request
from urllib.parse import urlsplit

from websockets.asyncio.client import connect

from . import __version__
from .owner import Owner, load_config
from .protocol import open_packet, seal

LOG = logging.getLogger(__name__)


class GatewayAccess:
    def __init__(self, path):
        self.path = Path(path)

    def __call__(self, resource, payload=None):
        if resource not in ("info", "state", "diagnostics/registers", "diagnostics/temperature-mapping"):
            raise ValueError("Unknown local resource")
        if (resource == "diagnostics/temperature-mapping") != (payload is not None):
            raise ValueError("Invalid local request")
        config = load_config(self.path)
        bind = config.get("bind", "127.0.0.1")
        if bind == "0.0.0.0":
            bind = "127.0.0.1"
        if bind == "::":
            bind = "[::1]"
        if not isinstance(bind, str) or any(c in bind for c in "/?#@\r\n"):
            raise ValueError("Invalid local gateway bind")
        port = config.get("port", 8756)
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid local gateway port")
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(f"http://{bind}:{port}/api/v1/{resource}", data=data,
            headers={"Authorization": "Bearer " + config["token"], "Content-Type": "application/json"})

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args):
                return None

        with urllib.request.build_opener(NoRedirect).open(request, timeout=3) as response:
            raw = response.read(15001)
        if len(raw) > 15000:
            raise ValueError("Gateway response too large")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("Invalid gateway response")
        return result


class Daemon:
    def __init__(self, relay, config_path="/etc/drevos/gateway.json",
                 data_dir="/var/lib/drevos-maintenance", socket_path="/run/drevos-maintenance/control.sock"):
        parts = urlsplit(relay)
        if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("Use a secure relay base URL")
        self.relay = relay.rstrip("/")
        self.socket_path = Path(socket_path)
        self.data_dir = Path(data_dir)
        self.gateway = GatewayAccess(config_path)
        self.relay_tasks = set()

        async def reload_mapping(mapping):
            await asyncio.to_thread(self.gateway, "diagnostics/temperature-mapping", mapping)

        self.owner = Owner(config_path, data_dir, self.gateway, reload_mapping, self.start_relay)

    def start_relay(self, session):
        task = asyncio.create_task(self.relay_session(session))
        self.relay_tasks.add(task)
        task.add_done_callback(self.relay_tasks.discard)

    async def relay_session(self, session):
        keys = session.credentials.copy()
        uri = self.relay.replace("https:", "wss:", 1) + "/v1/rooms/" + keys["room"] + "/socket"
        delay = 1
        try:
            while session.alive:
                try:
                    async with connect(uri, open_timeout=10, close_timeout=2, ping_interval=20,
                                       ping_timeout=15, max_size=24000, max_queue=1, proxy=None) as peer:
                        session.socket = peer
                        await peer.send(json.dumps({"type": "hello", "role": "device", "auth": keys["auth"],
                                                    "purpose": "support", "expiresAt": keys["expiresAt"]}))
                        delay = 1
                        async for raw in peer:
                            if not session.alive:
                                break
                            try:
                                frame = json.loads(raw)
                                if frame.get("type") == "ready":
                                    session.ready = frame.get("deviceOnline") is True
                                    continue
                                if frame.get("type") != "data":
                                    continue
                                message = open_packet(keys["key"], keys["room"], "app-to-pi", frame.get("payload"))
                            except Exception:
                                continue
                            # Exactly one command job runs at once. Poll requests never queue commands.
                            config = load_config(self.owner.config_path)
                            reply = await session.handle(message, {"name": str(config.get("name", "Drevos"))[:80],
                                "gatewayId": config["id"], "maintenanceVersion": __version__})
                            await peer.send(json.dumps({"type": "data", "payload": seal(keys["key"], keys["room"], "pi-to-app", reply)}))
                except asyncio.CancelledError:
                    raise
                except Exception:
                    session.ready = False
                    if session.alive:
                        LOG.info("Maintenance connection unavailable; temporary session remains bounded")
                        await asyncio.sleep(min(delay, max(0, session.deadline - session.monotonic())))
                        delay = min(5, delay * 2)
        finally:
            await session.close()
            keys.clear()

    async def control(self, reader, writer):
        result = {"ok": False, "error": "invalid_request"}
        try:
            raw = await asyncio.wait_for(reader.readline(), 4)
            if not raw.endswith(b"\n") or len(raw) > 8192:
                raise ValueError("Invalid request")
            message = json.loads(raw)
            if not isinstance(message, dict) or not self.owner.authorized(message.get("authorization")):
                result = {"ok": False, "error": "unauthorized"}
            else:
                data = await self.owner.handle(message.get("payload"))
                result = {"ok": True, "result": data}
        except (ValueError, TypeError, KeyError, asyncio.TimeoutError):
            result = {"ok": False, "error": "invalid_request"}
        except (OSError, RuntimeError):
            result = {"ok": False, "error": "operation_unavailable"}
        try:
            data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode() + b"\n"
            if len(data) > 16000:
                data = b'{"ok":false,"error":"response_too_large"}\n'
            writer.write(data)
            await writer.drain()
        finally:
            writer.close()
            with contextlib.suppress(ConnectionError, OSError):
                await writer.wait_closed()

    async def serve(self):
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.data_dir, 0o700)
        self.socket_path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
        if self.socket_path.exists():
            if not self.socket_path.is_socket():
                raise ValueError("Unexpected object at control socket path")
            self.socket_path.unlink()
        server = await asyncio.start_unix_server(self.control, path=str(self.socket_path), limit=8192)
        os.chown(self.socket_path, 0, grp.getgrnam("drevos-maintenance").gr_gid)
        os.chmod(self.socket_path, 0o660)
        stopped = asyncio.Event()
        loop = asyncio.get_running_loop()
        for event in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(event, stopped.set)
        try:
            async with server:
                while not stopped.is_set():
                    try:
                        await asyncio.wait_for(stopped.wait(), 1)
                    except asyncio.TimeoutError:
                        pass
                    if self.owner.session and not self.owner.session.alive:
                        await self.owner.close()
                    # The updater may defer restarting this daemon until its live session ends.
                    if self.owner.session is None and (self.socket_path.parent / "restart.pending").exists():
                        (self.socket_path.parent / "restart.pending").unlink()
                        break
        finally:
            await self.owner.close()
            for task in self.relay_tasks:
                task.cancel()
            await asyncio.gather(*self.relay_tasks, return_exceptions=True)
            self.socket_path.unlink(missing_ok=True)
