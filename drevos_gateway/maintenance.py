"""Authenticated gateway-to-local-helper bridge; never a public root listener."""
import json
import socket

SOCKET_PATH = "/run/drevos-maintenance/control.sock"


def request(token, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("action"), str):
        raise ValueError("Invalid maintenance request")
    data = json.dumps({"authorization": token, "payload": payload}, allow_nan=False).encode() + b"\n"
    if len(data) > 8192:
        raise ValueError("Maintenance request too large")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(4)
            peer.connect(SOCKET_PATH)
            peer.sendall(data)
            reply = bytearray()
            while not reply.endswith(b"\n"):
                chunk = peer.recv(4096)
                if not chunk:
                    raise OSError("Closed helper socket")
                reply.extend(chunk)
                if len(reply) > 16000:
                    raise ValueError("Invalid helper response")
        result = json.loads(reply)
        if not isinstance(result, dict):
            raise ValueError("Invalid helper response")
        if not result.get("ok"):
            raise ValueError(result.get("error", "maintenance_failed"))
        return result["result"]
    except (OSError, AttributeError):
        if payload["action"] == "status":
            return {"available": False, "active": False}
        raise ConnectionError("Install the Drevos maintenance update on the Pi") from None
