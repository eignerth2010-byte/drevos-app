import * as Crypto from "expo-crypto";
import { normalizeUrl } from "./gateway";
import {
  MaintenanceKeys,
  openMaintenance,
  sealMaintenance,
} from "./maintenanceProtocol";

const randomId = () =>
  Array.from(Crypto.getRandomBytes(16), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
type Pending = {
  resolve: (value: any) => void;
  reject: (error: Error) => void;
  timer: ReturnType<typeof setTimeout>;
};

/** Temporary full-system access. Never saves the code or normal oven pairing. */
export class MaintenanceClient {
  private socket?: WebSocket;
  private opening?: Promise<void>;
  private client = randomId();
  private boot?: string;
  private pending = new Map<string, Pending>();
  private connected = false;
  private closed = false;
  private writing = false;
  private relay: string;
  constructor(
    private keys: MaintenanceKeys,
    relay: string,
  ) {
    this.relay = normalizeUrl(relay);
    if (!this.relay.startsWith("https://")) throw Error("maintenance-relay");
  }
  private failAll() {
    for (const p of this.pending.values()) {
      clearTimeout(p.timer);
      p.reject(Error("maintenance-network"));
    }
    this.pending.clear();
  }
  suspend() {
    this.connected = false;
    this.boot = undefined;
    this.socket?.close();
    this.socket = undefined;
    this.opening = undefined;
    this.failAll();
  }
  close() {
    this.closed = true;
    this.suspend();
    this.keys = { code: "", expiresAt: 0, auth: "", key: "", room: "" };
  }
  private valid() {
    if (this.closed || Date.now() / 1000 >= this.keys.expiresAt)
      throw Error("maintenance-expired");
  }
  private connect(): Promise<void> {
    this.valid();
    if (this.connected && this.socket?.readyState === WebSocket.OPEN)
      return Promise.resolve();
    if (this.opening) return this.opening;
    const opening = new Promise<void>((resolve, reject) => {
      const ws = new WebSocket(
        this.relay.replace(/^https:/, "wss:") +
          "/v1/rooms/" +
          this.keys.room +
          "/socket",
      );
      this.socket = ws;
      const timer = setTimeout(() => {
        ws.close();
        reject(Error("maintenance-network"));
      }, 10000);
      ws.onopen = () =>
        ws.send(
          JSON.stringify({ type: "hello", role: "app", auth: this.keys.auth }),
        );
      ws.onmessage = (event) => {
        if (
          ws !== this.socket ||
          typeof event.data !== "string" ||
          event.data.length > 24000
        )
          return;
        try {
          this.valid();
          const frame = JSON.parse(event.data);
          if (frame.type === "ready") {
            clearTimeout(timer);
            this.connected = frame.deviceOnline === true;
            if (this.connected) resolve();
            else {
              ws.close();
              reject(Error("maintenance-offline"));
            }
          } else if (frame.type === "offline") {
            this.suspend();
          } else if (frame.type === "data") {
            const result = openMaintenance(
              this.keys,
              "pi-to-app",
              frame.payload,
            );
            if (result.client !== this.client || typeof result.id !== "string")
              return;
            const pending = this.pending.get(result.id);
            if (!pending) return;
            this.pending.delete(result.id);
            clearTimeout(pending.timer);
            if (
              typeof result.boot === "string" &&
              /^[a-f0-9]{32}$/.test(result.boot)
            )
              this.boot = result.boot;
            if (result.ok === true) pending.resolve(result.result);
            else
              pending.reject(
                Error(
                  "maintenance-" +
                    (typeof result.error === "string"
                      ? result.error
                      : "failed"),
                ),
              );
          }
        } catch {
          /* Invalid/expired frames never authorize a command. */
        }
      };
      ws.onerror = () => {
        clearTimeout(timer);
        reject(Error("maintenance-network"));
      };
      ws.onclose = () => {
        clearTimeout(timer);
        if (ws === this.socket) {
          this.connected = false;
          this.socket = undefined;
          this.boot = undefined;
          this.failAll();
        }
        reject(Error("maintenance-network"));
      };
    });
    this.opening = opening;
    return opening.finally(() => {
      if (this.opening === opening) this.opening = undefined;
    });
  }
  private async rpc(message: Record<string, unknown>) {
    this.valid();
    await this.connect();
    this.valid();
    const id = randomId(),
      ws = this.socket;
    if (!this.connected || ws?.readyState !== WebSocket.OPEN)
      throw Error("maintenance-network");
    return new Promise<any>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(Error("maintenance-network"));
      }, 10000);
      this.pending.set(id, { resolve, reject, timer });
      try {
        ws.send(
          JSON.stringify({
            type: "data",
            payload: sealMaintenance(
              this.keys,
              "app-to-pi",
              { ...message, id, client: this.client, boot: this.boot },
              Crypto.getRandomBytes(12),
            ),
          }),
        );
      } catch {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(Error("maintenance-network"));
      }
    });
  }
  async hello(label: string) {
    return this.rpc({ type: "hello", label });
  }
  async status() {
    if (!this.boot) await this.hello("Drevos Support");
    return this.rpc({ type: "status" });
  }
  async run(command: string, timeout = 120): Promise<{ job: string }> {
    if (this.writing) throw Error("maintenance-busy");
    this.writing = true;
    try {
      if (!this.boot) await this.hello("Drevos Support");
      const prepared = await this.rpc({ type: "prepare", command, timeout });
      if (typeof prepared?.ticket !== "string")
        throw Error("maintenance-invalid");
      // One execute only. A timeout is resolved by reading job status, never by retrying.
      return await this.rpc({ type: "execute", ticket: prepared.ticket });
    } finally {
      this.writing = false;
    }
  }
  async job(job: string, cursor: number) {
    if (!this.boot) await this.hello("Drevos Support");
    return this.rpc({ type: "job", job, cursor });
  }
  async cancel(job: string, cursor: number) {
    if (!this.boot) await this.hello("Drevos Support");
    return this.rpc({ type: "cancel", job, cursor });
  }
}
