"""Session-only, explicitly acknowledged Smart-series temperature mode.

This changes gateway permissions only. It never writes PLC settings or outputs.
Command confirmations are immutable, short-lived, and single use; a restart
returns to the standard permission range without changing the running oven.
"""
import re
import secrets
import time

from .controls import parse_number


MODELS = ("smart20", "smart30", "smart50")
TOKEN = re.compile(r"[a-f0-9]{32}")


class ThermalMode:
    def __init__(self, gateway_id, now=time.monotonic):
        self.gateway_id = gateway_id
        self.now = now
        self.mode = "standard"
        self.model = None
        self.revision = secrets.token_hex(16)
        self.pending = {}
        self.authorizations = {}

    @property
    def maximum(self):
        return 150 if self.mode == "extended" else 120

    def status(self):
        return {"version": 1, "mode": self.mode, "maxChamberC": self.maximum,
                "revision": self.revision, "supportedModels": list(MODELS)}

    def state_fields(self):
        return {"thermal_mode": self.mode, "chamber_max_c": self.maximum,
                "thermal_revision": self.revision}

    def clear_tickets(self):
        self.pending.clear()
        self.authorizations.clear()

    def _snapshot(self, state):
        if (state.get("available") is not True or state.get("controls_available") is not True
                or state.get("automatik") is not False or state.get("fahrenheit") is not False
                or type(state.get("heizung_freigabe")) is not bool):
            raise PermissionError("Fresh manual Celsius control state required")
        raw = state.get("kammertemperatur_soll_raw")
        if type(raw) is not int or not 0 <= raw <= 1500 or raw % 10:
            raise PermissionError("Invalid chamber target readback")
        return (self.gateway_id, self.revision, self.mode, raw,
                state["heizung_freigabe"], state["automatik"], state["fahrenheit"],
                state["available"], state["controls_available"])

    def _prune(self):
        now = self.now()
        self.pending = {key: value for key, value in self.pending.items() if value["expires"] > now}
        self.authorizations = {key: value for key, value in self.authorizations.items()
                               if value["expires"] > now}

    @staticmethod
    def _token(value):
        if not isinstance(value, str) or not TOKEN.fullmatch(value):
            raise ValueError("Invalid thermal token")
        return value

    @staticmethod
    def _protected(name, value):
        return name == "kammertemperatur_soll" or (name == "heizelement" and value == "ON")

    def request(self, payload, state):
        if not isinstance(payload, dict):
            raise ValueError("Invalid thermal request")
        self._prune()
        snapshot = self._snapshot(state)
        action = payload.get("action")
        if action == "mode":
            mode = payload.get("mode")
            if mode == "extended":
                if (set(payload) != {"action", "mode", "model", "sealConfirmed",
                                     "manufacturerConditionsConfirmed"}
                        or payload.get("model") not in MODELS
                        or payload.get("sealConfirmed") is not True
                        or payload.get("manufacturerConditionsConfirmed") is not True):
                    raise ValueError("Supported Smart model and installed replacement seal required")
            elif mode != "standard" or set(payload) != {"action", "mode"}:
                raise ValueError("Invalid mode change")
            if state["heizung_freigabe"]:
                raise PermissionError("Turn heat off before changing temperature mode")
            if mode == "standard" and state["kammertemperatur_soll_raw"] > 1200:
                raise PermissionError("Set chamber target to at most 120 C before leaving extended mode")
            self.mode = mode
            self.model = payload.get("model") if mode == "extended" else None
            self.revision = secrets.token_hex(16)
            self.clear_tickets()
            return self.status()
        if self.mode != "extended":
            raise PermissionError("Extended temperature mode is not active")
        if action == "prepare":
            if set(payload) != {"action", "name", "value"}:
                raise ValueError("Invalid thermal command preparation")
            name, value = payload["name"], payload["value"]
            if (not isinstance(name, str) or not isinstance(value, str) or len(value) > 16
                    or not self._protected(name, value)):
                raise ValueError("Only chamber targets and heat start use thermal confirmations")
            if name == "kammertemperatur_soll":
                parse_number(name, value, chamber_max=150)
            elif not 0 < state["kammertemperatur_soll_raw"] <= 1500:
                raise PermissionError("Set a valid positive chamber target before enabling heat")
            if len(self.pending) + len(self.authorizations) >= 16:
                raise PermissionError("Too many pending thermal confirmations")
            ticket = secrets.token_hex(16)
            self.pending[ticket] = {"name": name, "value": value, "snapshot": snapshot,
                                    "stage": 0, "expires": self.now() + 120}
            return {"ticket": ticket, "stage": 0, "expiresIn": 120,
                    "name": name, "value": value,
                    "chamberTargetC": state["kammertemperatur_soll_raw"] / 10}
        if action == "confirm":
            if set(payload) != {"action", "ticket", "stage"}:
                raise ValueError("Invalid thermal confirmation")
            token = self._token(payload["ticket"])
            entry = self.pending.pop(token, None)
            stage = payload["stage"]
            if (entry is None or type(stage) is not int or stage not in (1, 2)
                    or stage != entry["stage"] + 1 or snapshot != entry["snapshot"]):
                raise PermissionError("Expired or changed thermal confirmation; start again")
            if stage == 1:
                entry["stage"] = 1
                self.pending[token] = entry
                return {"ticket": token, "stage": 1,
                        "expiresIn": max(0, int(entry["expires"] - self.now()))}
            authorization = secrets.token_hex(16)
            self.authorizations[authorization] = {**entry, "expires": self.now() + 15}
            return {"authorization": authorization, "expiresIn": 15}
        raise ValueError("Unknown thermal action")

    def authorize(self, name, value, authorization, state):
        """Consume before dispatch; failed/uncertain operations are never retried."""
        self._prune()
        if self.mode != "extended" or not self._protected(name, value):
            if authorization is not None:
                raise PermissionError("Unexpected thermal authorization")
            return 120
        if authorization is None:
            raise PermissionError("Two explicit thermal confirmations required")
        token = self._token(authorization)
        entry = self.authorizations.pop(token, None)
        if (entry is None or entry["name"] != name or entry["value"] != value
                or entry["snapshot"] != self._snapshot(state)):
            raise PermissionError("Expired, changed or used thermal authorization")
        return 150
