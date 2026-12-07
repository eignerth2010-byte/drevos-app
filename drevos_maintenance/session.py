"""One explicitly granted, expiring full-system session with bounded command jobs."""
import asyncio
import codecs
import json
import os
import re
import secrets
import signal
import time

from .protocol import credentials, make_code


class CommandJob:
    def __init__(self, command, timeout):
        self.id = secrets.token_hex(16)
        self.command = command
        self.timeout = timeout
        self.process = None
        self.output = ""
        self.offset = 0
        self.exit_code = None
        self.done = False
        self.reason = ""
        self.task = None

    def _append(self, text):
        self.output += text
        if len(self.output) > 32768:
            excess = len(self.output) - 32768
            self.output = self.output[excess:]
            self.offset += excess

    async def _read(self):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while chunk := await self.process.stdout.read(4096):
            self._append(decoder.decode(chunk))
        self._append(decoder.decode(b"", final=True))

    async def run(self):
        reader = None
        try:
            spawning = asyncio.create_task(asyncio.create_subprocess_shell(
                self.command, executable="/bin/sh", stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                start_new_session=True, limit=8192,
            ))
            try:
                self.process = await asyncio.shield(spawning)
            except asyncio.CancelledError:
                self.process = await spawning
                raise
            reader = asyncio.create_task(self._read())
            await asyncio.wait_for(self.process.wait(), self.timeout)
            await asyncio.wait_for(reader, 2)
            self.exit_code = self.process.returncode
        except asyncio.TimeoutError:
            self.reason = "timeout"
        except asyncio.CancelledError:
            self.reason = "cancelled"
            raise
        except OSError:
            self.reason = "start_failed"
        finally:
            await self.terminate()
            if reader is not None and not reader.done():
                reader.cancel()
                await asyncio.gather(reader, return_exceptions=True)
            self.command = ""
            self.done = True

    async def terminate(self):
        if self.process is None:
            return
        if self.process.returncode is not None and not self.reason:
            self.exit_code = self.process.returncode
            return
        # Also terminate descendants holding stdout after the original shell exited.
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(self.process.wait(), 1)
        except asyncio.TimeoutError:
            pass
        # A shell can exit on TERM while a child ignores it. Always kill the
        # remaining group on cancellation/timeout, even if the leader exited.
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await self.process.wait()
        if self.exit_code is None:
            self.exit_code = self.process.returncode

    async def cancel(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    def snapshot(self, cursor=0):
        if type(cursor) is not int or cursor < 0 or cursor > self.offset + len(self.output):
            raise ValueError("Invalid output cursor")
        start = max(cursor, self.offset)
        text = self.output[start - self.offset:start - self.offset + 1000]
        return {"job": self.id, "output": text, "cursor": start + len(text),
                "truncated": cursor < self.offset, "done": self.done,
                "hasMore": start + len(text) < self.offset + len(self.output),
                "exitCode": self.exit_code, "reason": self.reason}


class Session:
    def __init__(self, duration=900, *, clock=time.time, monotonic=time.monotonic,
                 job_factory=CommandJob):
        self.clock, self.monotonic = clock, monotonic
        self.code = make_code(duration, now=clock())
        self.credentials = credentials(self.code, now=clock())
        self.deadline = monotonic() + self.credentials["expiresAt"] - clock()
        self.boot = secrets.token_hex(16)
        self.client = None
        self.client_label = ""
        self.seen = set()
        self.tickets = {}
        self.jobs = {}
        self.job_factory = job_factory
        self.closed = False
        self.socket = None
        self.last_activity = None
        self.ready = False

    @property
    def alive(self):
        return (not self.closed and self.clock() < self.credentials["expiresAt"]
                and self.monotonic() < self.deadline)

    def owner_status(self):
        return {"available": True, "active": self.alive,
                "code": self.code if self.alive else None,
                "expiresAt": self.credentials["expiresAt"] if self.alive else None,
                "connected": bool(self.client) and self.alive,
                "clientLabel": self.client_label if self.alive else "",
                "access": "full-system", "lastActivity": self.last_activity,
                "relayReady": self.ready and self.alive}

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.ready = False
        await asyncio.gather(*(job.cancel() for job in self.jobs.values()), return_exceptions=True)
        if self.socket:
            try:
                await self.socket.close(code=1000)
            except Exception:
                pass
        self.code = ""
        self.credentials.clear()
        self.tickets.clear()
        self.seen.clear()
        self.jobs.clear()
        self.client = None

    async def handle(self, message, info):
        identity = {"id": message.get("id"), "client": message.get("client"), "boot": self.boot}
        try:
            if not self.alive:
                raise PermissionError("expired")
            client, request_id = message.get("client"), message.get("id")
            if not isinstance(client, str) or not re.fullmatch(r"[a-f0-9]{32}", client):
                raise ValueError("client")
            if not isinstance(request_id, str) or not re.fullmatch(r"[a-f0-9]{32}", request_id):
                raise ValueError("request")
            if request_id in self.seen or len(self.seen) >= 2048:
                raise PermissionError("replay_or_limit")
            self.seen.add(request_id)
            kind = message.get("type")
            if kind == "hello":
                if self.client is not None and self.client != client:
                    raise PermissionError("claimed")
                label = message.get("label", "Support")
                if not isinstance(label, str) or not 1 <= len(label) <= 64 or any(ord(c) < 32 for c in label):
                    raise ValueError("label")
                self.client, self.client_label = client, label
                result = {"expiresAt": self.credentials["expiresAt"], "access": "full-system", **info}
            else:
                if client != self.client or message.get("boot") != self.boot:
                    raise PermissionError("session")
                if kind == "status":
                    result = {"expiresAt": self.credentials["expiresAt"], "access": "full-system",
                              "jobs": [{"id": job.id, "done": job.done} for job in self.jobs.values()]}
                elif kind == "prepare":
                    command, timeout = message.get("command"), message.get("timeout", 120)
                    if not isinstance(command, str) or not 1 <= len(command.encode()) <= 4096 or "\0" in command:
                        raise ValueError("command")
                    if type(timeout) is not int or not 1 <= timeout <= 600:
                        raise ValueError("timeout")
                    self.tickets = {k: v for k, v in self.tickets.items() if v[0] > self.monotonic()}
                    if len(self.tickets) >= 8:
                        raise PermissionError("busy")
                    ticket = secrets.token_hex(16)
                    self.tickets[ticket] = (self.monotonic() + 8, client, command, timeout)
                    result = {"ticket": ticket}
                elif kind == "execute":
                    ticket = self.tickets.pop(message.get("ticket"), None)
                    if not ticket or ticket[0] <= self.monotonic() or ticket[1] != client:
                        raise PermissionError("ticket")
                    if any(not job.done for job in self.jobs.values()):
                        raise PermissionError("busy")
                    job = self.job_factory(ticket[2], min(ticket[3], max(1, int(self.deadline - self.monotonic()))))
                    self.jobs = {k: v for k, v in self.jobs.items() if not v.done}
                    self.jobs[job.id] = job
                    job.task = asyncio.create_task(job.run())
                    result = {"job": job.id}
                elif kind in ("job", "cancel"):
                    job = self.jobs.get(message.get("job"))
                    if not job:
                        raise ValueError("job")
                    if kind == "cancel":
                        await job.cancel()
                    result = job.snapshot(message.get("cursor", 0))
                else:
                    raise ValueError("operation")
            self.last_activity = int(self.clock())
            return {**identity, "ok": True, "result": result}
        except PermissionError as error:
            return {**identity, "ok": False, "error": str(error)}
        except (ValueError, KeyError, TypeError):
            return {**identity, "ok": False, "error": "invalid"}
