"""Owner activation, private installation reports and confirmed register adoption."""
import asyncio
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import time

from drevos_gateway.verification import checked_mapping, find_temperature, reference
from .session import Session

FIELDS = (
    "kammertemperatur", "kerntemperatur", "kammertemperatur_soll", "kerntemperatur_ziel",
    "rauch_soll", "timer_dauer", "timer_restzeit", "timer_laufzeit", "heizung_freigabe",
    "rauch_freigabe", "konvektion", "luefter", "timer_laeuft", "automatik", "fahrenheit",
)


def load_config(path):
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError("Invalid local configuration")
    return value


def atomic_json(path, value, preserve=False):
    path = Path(path)
    previous = path.lstat() if preserve else None
    if previous and not stat.S_ISREG(previous.st_mode):
        raise ValueError("Configuration must be a regular file")
    data = (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    temporary = path.with_name("." + path.name + "." + secrets.token_hex(12))
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            if previous and os.name == "posix":
                os.fchown(file.fileno(), previous.st_uid, previous.st_gid)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class Owner:
    def __init__(self, config_path, data_dir, gateway, restart, on_start, *, now=time.time):
        self.config_path, self.data_dir = Path(config_path), Path(data_dir)
        self.gateway, self.restart, self.on_start = gateway, restart, on_start
        self.now = now
        self.session = None
        self.searches = {}
        self.snapshots = {}
        self.lock = asyncio.Lock()
        self.mapping_generation = 0

    def authorized(self, token):
        try:
            expected = load_config(self.config_path)["token"]
            return isinstance(token, str) and hmac.compare_digest(token.encode(), expected.encode())
        except (OSError, ValueError, KeyError):
            return False

    def status(self):
        if self.session and self.session.alive:
            value = self.session.owner_status()
        else:
            value = {"available": True, "active": False, "connected": False, "code": None, "expiresAt": None}
        value["verificationAvailable"] = (self.data_dir / "verification.json").exists()
        return value

    async def close(self):
        session, self.session = self.session, None
        if session:
            await session.close()

    async def call(self, resource):
        return await asyncio.to_thread(self.gateway, resource)

    async def _save_mapping(self, search):
        config = load_config(self.config_path)
        if config.get("id") != search["gatewayId"]:
            raise ValueError("Gateway identity changed")
        current = config.get("temperature_registers", {"chamber": 311, "core": 312})
        used = [search]
        try:
            mapping = checked_mapping({search["channel"]: search["samples"]}, current)
        except ValueError:
            # Both addresses can be swapped. Retain the pending proof and use
            # a separately confirmed second channel, never a duplicate address.
            other = next((item for item in reversed(list(self.searches.values()))
                if item["channel"] != search["channel"] and item["gatewayId"] == search["gatewayId"]
                and not item["adopted"] and 0 <= self.now() - item["startedAt"] < 600
                and item["samples"] and find_temperature(item["samples"])["confirmed"]), None)
            if other is None:
                return {"adopted": False, "adoptError": "channel_conflict"}
            try:
                mapping = checked_mapping({search["channel"]: search["samples"], other["channel"]: other["samples"]}, current)
            except ValueError:
                return {"adopted": False, "adoptError": "channel_conflict"}
            used.append(other)
        state = await self.call("state")
        if not state.get("available") or any(state.get(k) is not False for k in (
                "heizung_freigabe", "rauch_freigabe", "timer_laeuft", "automatik")):
            return {"adopted": False, "adoptError": "oven_not_idle"}
        updated = {**config, "temperature_registers": mapping}
        await asyncio.to_thread(atomic_json, self.config_path, updated, True)
        try:
            await self.restart(mapping)
        except Exception:
            await asyncio.to_thread(atomic_json, self.config_path, config, True)
            try:
                await self.restart(current)
            except Exception:
                pass
            raise OSError("Gateway restart failed; previous mapping restored") from None
        self.mapping_generation += 1
        for item in used:
            item["adopted"] = mapping
        return {"adopted": True, "temperatureRegisters": mapping}

    async def handle(self, payload):
        if not isinstance(payload, dict) or not isinstance(payload.get("action"), str):
            raise ValueError("Invalid owner action")
        action = payload["action"]
        if action == "status":
            return self.status()
        if action == "stop":
            # Revocation must not wait behind a slow read, comparison or update.
            await self.close()
            return self.status()
        async with self.lock:
            if action == "start":
                if payload.get("grant") != "full-system-access":
                    raise ValueError("Explicit full-system grant required")
                if self.session and self.session.alive:
                    return self.status()
                await self.close()
                self.session = Session(payload.get("duration", 900))
                self.on_start(self.session)
                return self.status()
            if action == "verification-read":
                info, state = await self.call("info"), await self.call("state")
                snapshot_id = secrets.token_hex(16)
                self.snapshots = {k: v for k, v in self.snapshots.items() if self.now() - v["observedAt"] < 300}
                if len(self.snapshots) >= 8:
                    raise ValueError("Too many comparisons")
                snapshot = {"id": snapshot_id, "gatewayId": info["id"], "observedAt": self.now(),
                            "available": state.get("available") is True,
                            "values": {k: state.get(k) for k in FIELDS}}
                self.snapshots[snapshot_id] = snapshot
                return snapshot
            if action == "verification-save":
                snapshot = self.snapshots.get(payload.get("snapshot"))
                checks = payload.get("checks")
                if not snapshot or not 0 <= self.now() - snapshot["observedAt"] < 300 or not snapshot["available"]:
                    raise ValueError("Read a fresh available snapshot first")
                if not isinstance(checks, dict) or set(checks) != set(FIELDS):
                    raise ValueError("Mark every value correct, different or not checkable")
                items = {}
                for field, check in checks.items():
                    if not isinstance(check, dict) or check.get("status") not in ("correct", "different", "unknown"):
                        raise ValueError("Invalid comparison result")
                    display = check.get("display", "")
                    if not isinstance(display, str) or len(display) > 64 or any(ord(c) < 32 for c in display):
                        raise ValueError("Invalid display value")
                    items[field] = {"status": check["status"], "display": display,
                                    "observed": snapshot["values"][field]}
                report = {"gatewayId": snapshot["gatewayId"], "observedAt": snapshot["observedAt"],
                          "checkedAt": self.now(), "items": items}
                await asyncio.to_thread(atomic_json, self.data_dir / "verification.json", report)
                return {"saved": True, "controlPermissionChanged": False}
            if action == "verification-report":
                try:
                    return {"report": load_config(self.data_dir / "verification.json")}
                except FileNotFoundError:
                    return {"report": None}
            if action == "search-start":
                channel = payload.get("channel")
                if channel not in ("chamber", "core"):
                    raise ValueError("Choose chamber or core")
                info = await self.call("info")
                self.searches = {k: v for k, v in self.searches.items() if 0 <= self.now() - v["startedAt"] < 600}
                if len(self.searches) >= 8:
                    raise ValueError("Too many register searches")
                search_id = secrets.token_hex(16)
                self.searches[search_id] = {"channel": channel, "gatewayId": info["id"],
                                          "startedAt": self.now(), "samples": [], "adopted": None}
                return {"search": search_id, "first": 300, "last": 319, "scale": 10}
            if action == "search-sample":
                search = self.searches.get(payload.get("search"))
                if not search or not 0 <= self.now() - search["startedAt"] < 600 or search["adopted"]:
                    raise ValueError("Start a new register search")
                reference(payload.get("display"))
                if len(search["samples"]) >= 8:
                    raise ValueError("Start a new register search")
                raw = await self.call("diagnostics/registers")
                if raw.get("id") != search["gatewayId"] or raw.get("first") != 300 or not 0 <= self.now() - raw.get("observedAt", 0) <= 5:
                    raise ValueError("Fresh register snapshot unavailable")
                sample = {"display": payload["display"], "words": raw["words"]}
                result = find_temperature(search["samples"] + [sample])
                search["samples"].append(sample)
                adopted = {"adopted": False}
                if payload.get("adopt") is True and result["confirmed"]:
                    adopted = await self._save_mapping(search)
                return {**result, **adopted, "observedAt": raw["observedAt"]}
            raise ValueError("Unknown owner action")
