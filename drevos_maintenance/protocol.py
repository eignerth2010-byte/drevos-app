"""Short-lived support capabilities, separate from the owner's normal pairing."""
import hashlib
import json
import re
import secrets
import time
import base64

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
DEFAULT_DURATION = 900
MAX_DURATION = 1800
MAX_PLAIN = 12000


def _format(payload):
    value = int.from_bytes(payload, "big")
    text = "".join(ALPHABET[(value >> shift) & 31] for shift in range(155, -1, -5))
    return "DVS1-" + "-".join(text[i:i + 4] for i in range(0, 32, 4))


def make_code(duration=DEFAULT_DURATION, *, now=None, seed=None):
    if type(duration) is not int or not 60 <= duration <= MAX_DURATION:
        raise ValueError("Invalid maintenance duration")
    stamp = int(time.time() if now is None else now)
    seed = secrets.token_bytes(16) if seed is None else seed
    if not isinstance(seed, bytes) or len(seed) != 16:
        raise ValueError("Invalid private seed")
    return _format((stamp + duration).to_bytes(4, "big") + seed)


def credentials(code, *, now=None):
    if not isinstance(code, str) or len(code) > 80:
        raise ValueError("Invalid maintenance code")
    compact = re.sub(r"[\s-]", "", code.upper())
    if not compact.startswith("DVS1") or len(compact) != 36:
        raise ValueError("Invalid maintenance code")
    value = 0
    for char in compact[4:]:
        if char not in ALPHABET:
            raise ValueError("Invalid maintenance code")
        value = (value << 5) | ALPHABET.index(char)
    payload = value.to_bytes(20, "big")
    expires = int.from_bytes(payload[:4], "big")
    stamp = time.time() if now is None else now
    if not 0 < expires - stamp <= MAX_DURATION + 30:
        raise ValueError("Maintenance code expired or device clock incorrect")

    def derive(label):
        return hashlib.sha256(("drevos-support:1:" + label + ":" + payload.hex()).encode("ascii")).hexdigest()

    return {"code": _format(payload), "expiresAt": expires,
            "room": derive("room")[:32], "auth": derive("auth"), "key": derive("key")}


def seal(key, room, direction, message, nonce=None):
    if direction not in ("app-to-pi", "pi-to-app"):
        raise ValueError("Invalid direction")
    data = json.dumps(message, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    if len(data) > MAX_PLAIN:
        raise ValueError("Maintenance response too large")
    nonce = secrets.token_bytes(12) if nonce is None else nonce
    if len(nonce) != 12:
        raise ValueError("Invalid nonce")
    aad = f"drevos-support:1:{room}:{direction}".encode("ascii")
    encrypted = AESGCM(bytes.fromhex(key)).encrypt(nonce, data, aad)
    return json.dumps({"v": 1, "n": base64.b64encode(nonce).decode(),
                       "c": base64.b64encode(encrypted).decode()}, separators=(",", ":"))


def open_packet(key, room, direction, packet):
    if direction not in ("app-to-pi", "pi-to-app") or not isinstance(packet, str) or len(packet) > 20000:
        raise ValueError("Invalid maintenance packet")
    envelope = json.loads(packet)
    if not isinstance(envelope, dict) or set(envelope) != {"v", "n", "c"} or type(envelope["v"]) is not int or envelope["v"] != 1:
        raise ValueError("Invalid maintenance envelope")
    nonce = base64.b64decode(envelope["n"], validate=True)
    encrypted = base64.b64decode(envelope["c"], validate=True)
    if len(nonce) != 12 or not 16 <= len(encrypted) <= MAX_PLAIN + 16:
        raise ValueError("Invalid maintenance packet size")
    aad = f"drevos-support:1:{room}:{direction}".encode("ascii")
    result = json.loads(AESGCM(bytes.fromhex(key)).decrypt(nonce, encrypted, aad))
    if not isinstance(result, dict):
        raise ValueError("Invalid maintenance message")
    return result
