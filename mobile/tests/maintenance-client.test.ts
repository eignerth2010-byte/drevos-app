import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { randomBytes } from "node:crypto";
vi.mock("expo-crypto", () => ({
  getRandomBytes: (n: number) => Uint8Array.from(randomBytes(n)),
}));
import { MaintenanceClient } from "../src/maintenanceClient";
import { openMaintenance, sealMaintenance } from "../src/maintenanceProtocol";
const boot = "03".repeat(16);
const keys = () => ({
  code: "synthetic-not-an-owner-token",
  room: "02".repeat(16),
  auth: "04".repeat(32),
  key: "01".repeat(32),
  expiresAt: Math.floor(Date.now() / 1000) + 900,
});
class Socket {
  static OPEN = 1;
  static instances: Socket[] = [];
  static executed = 0;
  static loseReply = false;
  readyState = 0;
  onopen: any;
  onmessage: any;
  onclose: any;
  onerror: any;
  messages: any[] = [];
  constructor(public url: string) {
    Socket.instances.push(this);
    queueMicrotask(() => {
      this.readyState = 1;
      this.onopen?.();
    });
  }
  emit(data: any) {
    queueMicrotask(() => {
      if (this.readyState === 1)
        this.onmessage?.({ data: JSON.stringify(data) });
    });
  }
  send(raw: string) {
    const frame = JSON.parse(raw);
    if (frame.type === "hello") {
      this.emit({ type: "ready", deviceOnline: true });
      return;
    }
    const m = openMaintenance(keys(), "app-to-pi", frame.payload);
    this.messages.push(m);
    let result: any;
    if (m.type === "hello")
      result = {
        expiresAt: keys().expiresAt,
        access: "full-system",
        gatewayId: "fixture-gateway",
      };
    else {
      expect(m.boot).toBe(boot);
      if (m.type === "prepare") result = { ticket: "05".repeat(16) };
      else if (m.type === "execute") {
        Socket.executed++;
        if (Socket.loseReply) {
          this.close();
          return;
        }
        result = { job: "06".repeat(16) };
      } else if (m.type === "status")
        result = { jobs: [{ id: "06".repeat(16), done: false }] };
      else
        result = { output: "fixture", cursor: 7, done: true, hasMore: false };
    }
    this.emit({
      type: "data",
      payload: sealMaintenance(
        keys(),
        "pi-to-app",
        { id: m.id, client: m.client, boot, ok: true, result },
        randomBytes(12),
      ),
    });
  }
  close() {
    if (this.readyState === 3) return;
    this.readyState = 3;
    queueMicrotask(() => this.onclose?.());
  }
}
beforeEach(() => {
  Socket.instances = [];
  Socket.executed = 0;
  Socket.loseReply = false;
  vi.stubGlobal("WebSocket", Socket);
});
afterEach(() => {
  Socket.instances.forEach((s) => s.close());
  vi.unstubAllGlobals();
});
it("keeps temporary credentials out of URLs and reclaims the same client after backgrounding", async () => {
  const c = new MaintenanceClient(keys(), "https://relay.example");
  await c.hello("Support");
  const client = Socket.instances[0].messages[0].client;
  c.suspend();
  expect((await c.job("06".repeat(16), 0)).output).toBe("fixture");
  expect(Socket.instances[1].messages[0].type).toBe("hello");
  expect(Socket.instances[1].messages[0].client).toBe(client);
  expect(Socket.instances[1].url).not.toContain(keys().auth);
  c.close();
  await expect(c.status()).rejects.toThrow("expired");
});
it("never retries an uncertain root command and allows status recovery", async () => {
  const c = new MaintenanceClient(keys(), "https://relay.example");
  Socket.loseReply = true;
  await expect(c.run("printf fixture")).rejects.toThrow("network");
  expect(Socket.executed).toBe(1);
  expect((await c.status()).jobs).toHaveLength(1);
  expect(Socket.executed).toBe(1);
  c.close();
});
