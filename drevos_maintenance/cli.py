"""Local owner tools and an encrypted, non-persistent supporter terminal."""
import argparse
import asyncio
import getpass
import json
from pathlib import Path
import secrets
import socket
import sys

DEFAULT_RELAY = "https://drevos-relay.eigner-th2010.workers.dev"


def owner_request(payload, config_path="/etc/drevos/gateway.json",
                  socket_path="/run/drevos-maintenance/control.sock"):
    # Imported lazily: the supporter terminal also works on Windows/macOS.
    from .owner import load_config
    token = load_config(config_path)["token"]
    request = json.dumps({"authorization": token, "payload": payload}).encode() + b"\n"
    if len(request) > 8192:
        raise ValueError("Request too large")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(5)
        peer.connect(socket_path)
        peer.sendall(request)
        with peer.makefile("rb") as stream:
            raw = stream.readline(16001)
    if len(raw) > 16000 or not raw.endswith(b"\n"):
        raise ValueError("Invalid maintenance response")
    value = json.loads(raw)
    if value.get("ok") is not True:
        raise ValueError("Maintenance action unavailable: " + str(value.get("error")))
    return value["result"]


def verify(request=owner_request, prompt=input, write=print):
    from .owner import FIELDS
    snapshot = request({"action": "verification-read"})
    if not snapshot.get("available"):
        raise ValueError("Ofen nicht erreichbar / Oven unavailable. Check the cable and gateway first.")
    write("Display vergleichen / Compare the oven display. j=yes, n=different, ?=not checkable.")
    checks = {}
    for field in FIELDS:
        observed = snapshot["values"].get(field)
        while True:
            answer = prompt(f"{field}: {observed} — stimmt/correct? [j/n/?] ").strip().lower()
            if answer in ("j", "y", "n", "?", ""):
                break
        status = "correct" if answer in ("j", "y") else "different" if answer == "n" else "unknown"
        display = prompt("Tatsächlicher Displaywert / Actual display value: ").strip() if status == "different" else ""
        checks[field] = {"status": status, "display": display}
    request({"action": "verification-save", "snapshot": snapshot["id"], "checks": checks})
    write("Vergleich privat gespeichert. / Comparison saved privately. No control permission changed.")
    for channel, field in (("chamber", "kammertemperatur"), ("core", "kerntemperatur")):
        if checks[field]["status"] == "different":
            answer = prompt(f"{channel}: D300–D319 jetzt suchen / search now? [j/n] ").strip().lower()
            if answer in ("j", "y"):
                search_temperature(channel, request, prompt, write)


def search_temperature(channel, request=owner_request, prompt=input, write=print):
    search = request({"action": "search-start", "channel": channel})["search"]
    write("Nur lesen: D300–D319. Mindestens 3 verschiedene Displaywerte vergleichen.")
    write("Read only. Change the probe temperature, not a PLC value. Leave heating/smoke/timer OFF.")
    for _ in range(8):
        display = prompt("Display °C (Enter = abbrechen/cancel): ").strip()
        if not display:
            return
        result = request({"action": "search-sample", "search": search, "display": display, "adopt": True})
        write("Kandidaten / candidates: " + ", ".join("D" + str(n) for n in result["candidates"]))
        if result.get("adopted"):
            write(f"Übernommen / adopted: {channel} = D{result['register']} ÷ 10. Compare again.")
            return
        if result.get("adoptError"):
            write("Übernahme ausstehend: Ofen muss ruhen. / Adoption pending: the oven must be idle.")
        elif not result["candidates"]:
            write("Kein eindeutiger Treffer. Keine Änderung. / No match; configuration unchanged.")
            return
    write("Suche beenden und mit neuen Vergleichswerten wiederholen. / Restart with new comparisons.")


class Supporter:
    def __init__(self, code, relay=DEFAULT_RELAY):
        from .protocol import credentials
        from urllib.parse import urlsplit
        parts = urlsplit(relay)
        if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("Use an HTTPS relay base URL")
        self.keys = credentials(code)
        self.uri = relay.rstrip("/").replace("https:", "wss:", 1) + "/v1/rooms/" + self.keys["room"] + "/socket"
        self.client = secrets.token_hex(16)
        self.boot = None
        self.peer = None

    async def __aenter__(self):
        from websockets.asyncio.client import connect
        self.peer = await connect(self.uri, open_timeout=10, close_timeout=2, max_size=24000, proxy=None)
        try:
            await self.peer.send(json.dumps({"type": "hello", "role": "app", "auth": self.keys["auth"]}))
            ready = json.loads(await asyncio.wait_for(self.peer.recv(), 10))
            if ready.get("type") != "ready" or ready.get("deviceOnline") is not True:
                raise ValueError("Maintenance session offline")
            self.info = await self.rpc({"type": "hello", "label": "Drevos Support CLI"})
            return self
        except BaseException:
            await self.__aexit__(None, None, None)
            raise

    async def __aexit__(self, *args):
        if self.peer:
            await self.peer.close()
        self.keys.clear()

    async def rpc(self, message):
        from .protocol import credentials, open_packet, seal
        credentials(self.keys["code"])
        request_id = secrets.token_hex(16)
        message = {**message, "id": request_id, "client": self.client, "boot": self.boot}
        await self.peer.send(json.dumps({"type": "data", "payload": seal(self.keys["key"], self.keys["room"], "app-to-pi", message)}))
        async with asyncio.timeout(12):
            while True:
                frame = json.loads(await self.peer.recv())
                if frame.get("type") == "offline":
                    raise ValueError("Maintenance session ended")
                if frame.get("type") != "data":
                    continue
                reply = open_packet(self.keys["key"], self.keys["room"], "pi-to-app", frame["payload"])
                if reply.get("id") != request_id or reply.get("client") != self.client:
                    continue
                if reply.get("ok") is not True:
                    raise ValueError("Maintenance action rejected: " + str(reply.get("error")))
                self.boot = reply["boot"]
                return reply["result"]

    async def run(self, command, timeout=600, write=None):
        write = write or (lambda value: print(value, end="", flush=True))
        prepared = await self.rpc({"type": "prepare", "command": command, "timeout": timeout})
        # Never retry execute after an uncertain network result.
        job = (await self.rpc({"type": "execute", "ticket": prepared["ticket"]}))["job"]
        cursor = 0
        try:
            while True:
                result = await self.rpc({"type": "job", "job": job, "cursor": cursor})
                if result["truncated"]:
                    write("\n[older output truncated]\n")
                write(result["output"])
                cursor = result["cursor"]
                if result["done"] and not result.get("hasMore"):
                    return result["exitCode"]
                await asyncio.sleep(.2 if result.get("hasMore") else 1)
        except BaseException:
            try:
                await self.rpc({"type": "cancel", "job": job, "cursor": cursor})
            except Exception:
                pass
            raise


async def connect_cli(args):
    code = Path(args.code_file).read_text().strip() if args.code_file else getpass.getpass("Privater Wartungscode / Private maintenance code: ")
    async with Supporter(code, args.relay) as supporter:
        print("Vollzugriff / Full access:", supporter.info.get("name"), "— commands run as root.")
        if args.command_file:
            return await supporter.run(Path(args.command_file).read_text())
        while True:
            command = await asyncio.to_thread(input, "drevos-support> ")
            if command.strip() in ("exit", "quit"):
                return 0
            if command.strip():
                status = await supporter.run(command)
                print(f"\nExit: {status}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Drevos private, explicitly activated maintenance")
    parser.add_argument("--config", default="/etc/drevos/gateway.json")
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("start")
    start.add_argument("--minutes", type=int, default=15, choices=range(1, 31))
    commands.add_parser("stop")
    status = commands.add_parser("status")
    status.add_argument("--show-code", action="store_true", help="Display private code locally")
    commands.add_parser("verify")
    search = commands.add_parser("search")
    search.add_argument("channel", choices=("chamber", "core"))
    serve = commands.add_parser("serve")
    serve.add_argument("--relay", default=DEFAULT_RELAY)
    connect = commands.add_parser("connect")
    connect.add_argument("--relay", default=DEFAULT_RELAY)
    connect.add_argument("--code-file", help="Private local file; never pass the code as a shell argument")
    connect.add_argument("--command-file", help="Run exactly once, then disconnect")
    args = parser.parse_args(argv)
    request = lambda payload: owner_request(payload, args.config)
    try:
        if args.action == "serve":
            from .daemon import Daemon
            asyncio.run(Daemon(args.relay, args.config).serve())
        elif args.action == "connect":
            return asyncio.run(connect_cli(args)) or 0
        elif args.action == "verify":
            verify(request)
        elif args.action == "search":
            search_temperature(args.channel, request)
        else:
            payload = {"action": args.action}
            if args.action == "start":
                payload.update(grant="full-system-access", duration=args.minutes * 60)
            value = request(payload)
            if args.action != "start" and not getattr(args, "show_code", False):
                value.pop("code", None)
            print(json.dumps(value, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyboardInterrupt, EOFError):
        # Never include exception text that could embed tokens, code or command contents.
        print("Drevos: Aktion nicht abgeschlossen. Verbindung und lokalen Dienst prüfen. / Action not completed. Check the connection and local service.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
