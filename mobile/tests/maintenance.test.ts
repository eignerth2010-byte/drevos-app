import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import {
  decodeMaintenanceCode,
  maintenanceKeys,
  openMaintenance,
  sealMaintenance,
} from "../src/maintenanceProtocol";
import { open as openNormalPairing } from "../src/cloud-protocol";
import fixture from "./maintenance-vector.json";

const digest = async (value: string) =>
  createHash("sha256").update(value).digest("hex");
describe("Temporary maintenance capabilities", () => {
  it("derives exactly the Python keys and encrypted packet from a synthetic code", async () => {
    const keys = await maintenanceKeys(fixture.keys.code, digest, fixture.now);
    expect(keys).toEqual(fixture.keys);
    expect(
      sealMaintenance(
        keys,
        "app-to-pi",
        fixture.message,
        Uint8Array.from({ length: 12 }, (_, i) => i),
      ),
    ).toBe(fixture.packet);
    expect(openMaintenance(keys, "app-to-pi", fixture.packet)).toEqual(
      fixture.message,
    );
  });
  it("rejects expired, malformed and excessively distant codes before connecting", () => {
    expect(() =>
      decodeMaintenanceCode(fixture.keys.code, fixture.keys.expiresAt),
    ).toThrow("maintenance-expired");
    expect(() =>
      decodeMaintenanceCode(fixture.keys.code, fixture.now - 2000),
    ).toThrow("maintenance-expired");
    for (const code of [
      "123456",
      fixture.keys.code + "A",
      fixture.keys.code.replace("DVS1", "DVS2"),
      "X".repeat(81),
    ])
      expect(() => decodeMaintenanceCode(code, fixture.now)).toThrow();
  });
  it("authenticates direction, room and ciphertext, and does not grant normal oven access", () => {
    expect(() =>
      openMaintenance(fixture.keys, "pi-to-app", fixture.packet),
    ).toThrow();
    expect(() =>
      openMaintenance(
        { ...fixture.keys, room: "f".repeat(32) },
        "app-to-pi",
        fixture.packet,
      ),
    ).toThrow();
    const packet = JSON.parse(fixture.packet);
    packet.c = (packet.c[0] === "A" ? "B" : "A") + packet.c.slice(1);
    expect(() =>
      openMaintenance(fixture.keys, "app-to-pi", JSON.stringify(packet)),
    ).toThrow();
    expect(() =>
      openNormalPairing(
        fixture.keys.key,
        fixture.keys.room,
        "app-to-pi",
        fixture.packet,
      ),
    ).toThrow();
  });
  it("accepts case and spacing but never includes the original pairing token", async () => {
    const keys = await maintenanceKeys(
      fixture.keys.code.toLowerCase().replaceAll("-", " "),
      digest,
      fixture.now,
    );
    expect(keys).toEqual(fixture.keys);
    expect(Object.keys(keys).sort()).toEqual([
      "auth",
      "code",
      "expiresAt",
      "key",
      "room",
    ]);
  });
});
