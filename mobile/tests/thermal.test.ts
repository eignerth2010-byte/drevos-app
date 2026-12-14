import { describe, expect, it, vi } from "vitest";
import {
  discover,
  extendedMode,
  numberMaximum,
  parseNumber,
  commandFor,
  Command,
} from "../src/model";
import { readingsFromGateway } from "../src/gateway";
import { thermalStatus } from "../src/thermal";
import { INFO, STATE, json, setup } from "./fixtures";

const info = { ...INFO, thermal_version: 1 as const };
const state = {
  ...STATE,
  thermal_mode: "extended",
  chamber_max_c: 150,
  thermal_revision: "current-revision",
};
const status = {
  version: 1,
  mode: "extended",
  maxChamberC: 150,
  revision: "current-revision",
  supportedModels: ["smart20", "smart30", "smart50"],
};
function connection(
  overrides?: (url: string, init: RequestInit) => Response | undefined,
) {
  return setup((url, init) => {
    const overridden = overrides?.(url, init);
    if (overridden) return overridden;
    if (init.method === "GET")
      return json(
        url.endsWith("/info")
          ? info
          : url.endsWith("/thermal")
            ? status
            : state,
      );
    const payload = JSON.parse(String(init.body));
    if (url.endsWith("/thermal")) {
      if (payload.action === "prepare")
        return json({
          ticket: "one-use-ticket",
          stage: 0,
          expiresIn: 120,
          name: payload.name,
          value: payload.value,
          chamberTargetC: state.kammertemperatur_soll,
        });
      if (payload.action === "confirm")
        return json(
          payload.stage === 1
            ? { ticket: "one-use-ticket", stage: 1, expiresIn: 100 }
            : { authorization: "one-use-authorization", expiresIn: 15 },
        );
      if (payload.action === "mode")
        return json({
          ...status,
          mode: payload.mode,
          maxChamberC: payload.mode === "extended" ? 150 : 120,
        });
    }
    return json(state);
  });
}
const writes = (x: ReturnType<typeof setup>) =>
  x.fetcher.mock.calls
    .filter(([, i]) => i.method === "POST")
    .map(([url, init]) => ({
      path: new URL(url).pathname,
      ...JSON.parse(init.body),
    }));

describe("extended thermal capability", () => {
  it("keeps old and standard gateways at120 and requires explicit consistent extended metadata", () => {
    const old = discover(readingsFromGateway(INFO, STATE))[0];
    old.entities.kammertemperatur_soll.attributes.max = 150;
    expect(extendedMode(old)).toBe(false);
    expect(() =>
      commandFor(old, { key: "kammertemperatur_soll", value: 150 }),
    ).toThrow("invalid");
    const extended = discover(readingsFromGateway(info, state))[0];
    expect(extendedMode(extended)).toBe(true);
    expect(
      parseNumber(
        "150",
        "kammertemperatur_soll",
        extended.entities.kammertemperatur_soll,
      ),
    ).toBe(150);
    expect(() =>
      parseNumber(
        "151",
        "kammertemperatur_soll",
        extended.entities.kammertemperatur_soll,
      ),
    ).toThrow("invalid");
    expect(
      numberMaximum(
        "kerntemperatur_ziel",
        extended.entities.kerntemperatur_ziel,
      ),
    ).toBe(115);
    for (const bad of [
      { ...state, thermal_mode: "standard" },
      { ...state, chamber_max_c: 999 },
      { ...state, thermal_revision: "" },
      { ...state, thermal_mode: "unknown" },
    ])
      expect(() => readingsFromGateway(info, bad)).toThrow("server");
    expect(() => thermalStatus({ ...status, maxChamberC: 999 })).toThrow();
    expect(() =>
      thermalStatus({ ...status, supportedModels: ["unverified"] }),
    ).toThrow();
  });
  it.each<Command>([
    { key: "kammertemperatur_soll", value: 150 },
    { key: "kammertemperatur_soll", value: 100 },
    { key: "kammertemperatur_soll", value: 0 },
    { key: "heizelement", value: true },
  ])(
    "requires two sequential confirmations for $key $value in extended mode",
    async (command) => {
      const x = connection(),
        confirm = vi.fn(async (_step: 1 | 2) => true);
      await x.client.command(INFO.id, command, undefined, confirm);
      expect(confirm.mock.calls.map((args) => args[0])).toEqual([1, 2]);
      expect(writes(x).map((p) => p.path)).toEqual([
        "/api/v1/thermal",
        "/api/v1/thermal",
        "/api/v1/thermal",
        "/api/v1/command",
      ]);
      expect(writes(x).map((p) => p.action ?? "execute")).toEqual([
        "prepare",
        "confirm",
        "confirm",
        "execute",
      ]);
      expect(writes(x).at(-1)?.thermalAuthorization).toBe(
        "one-use-authorization",
      );
    },
  );
  it.each([1, 2])(
    "cancel at step%s prevents the PLC command and later confirmation",
    async (cancelAt) => {
      const x = connection(),
        seen: number[] = [];
      await expect(
        x.client.command(
          INFO.id,
          { key: "kammertemperatur_soll", value: 150 },
          undefined,
          async (step) => {
            seen.push(step);
            return step !== cancelAt;
          },
        ),
      ).rejects.toThrow("cancelled");
      expect(seen).toEqual(cancelAt === 1 ? [1] : [1, 2]);
      expect(writes(x).some((p) => p.path.endsWith("/command"))).toBe(false);
      expect(writes(x).filter((p) => p.action === "confirm").length).toBe(
        cancelAt - 1,
      );
    },
  );
  it("blocks older clients from protected writes without opening a ticket", async () => {
    const x = connection();
    await expect(
      x.client.command(INFO.id, { key: "heizelement", value: true }),
    ).rejects.toThrow("permission");
    expect(writes(x)).toEqual([]);
  });
  it("refuses a stale screen revision before prompting or writing", async () => {
    const x = connection(),
      confirm = vi.fn(async () => true);
    await expect(
      x.client.command(
        INFO.id,
        { key: "heizelement", value: true },
        undefined,
        confirm,
        "older-revision",
      ),
    ).rejects.toThrow("permission");
    expect(confirm).not.toHaveBeenCalled();
    expect(writes(x)).toEqual([]);
  });
  it("never adds thermal prompts for heatOFF, other controls, or standard operation", async () => {
    const confirm = vi.fn(async () => true);
    for (const command of [
      { key: "heizelement", value: false },
      { key: "rauch_soll", value: 45 },
    ] as Command[]) {
      const x = connection();
      await x.client.command(INFO.id, command, undefined, confirm);
      expect(writes(x)).toHaveLength(1);
      expect(writes(x)[0].path).toBe("/api/v1/command");
    }
    const normal = setup();
    await normal.client.command(
      INFO.id,
      { key: "kammertemperatur_soll", value: 120 },
      undefined,
      confirm,
    );
    expect(confirm).not.toHaveBeenCalled();
    expect(writes(normal)).toHaveLength(1);
  });
  it("aborting between confirmations never authorizes or executes the command", async () => {
    const x = connection(),
      controller = new AbortController();
    await expect(
      x.client.command(
        INFO.id,
        { key: "heizelement", value: true },
        controller.signal,
        async (step) => {
          if (step === 2) controller.abort();
          return true;
        },
      ),
    ).rejects.toThrow("cancelled");
    expect(
      writes(x)
        .map((p) => p.stage)
        .filter(Boolean),
    ).toEqual([1]);
    expect(writes(x).some((p) => p.path.endsWith("/command"))).toBe(false);
  });
  it("rejects corrupted confirmation responses without a write or automatic retry", async () => {
    const x = connection((url, init) =>
      init.method === "POST" &&
      url.endsWith("/thermal") &&
      JSON.parse(String(init.body)).stage === 1
        ? json({ ticket: "different-ticket", stage: 1 })
        : undefined,
    );
    await expect(
      x.client.command(
        INFO.id,
        { key: "heizelement", value: true },
        undefined,
        async () => true,
      ),
    ).rejects.toThrow("server");
    expect(writes(x).map((p) => p.action)).toEqual(["prepare", "confirm"]);
  });
  it("reads and changes mode without sending a PLC command, keeping prerequisites explicit", async () => {
    const x = connection();
    expect((await x.client.thermal()).mode).toBe("extended");
    await x.client.setThermalMode({
      action: "mode",
      mode: "extended",
      model: "smart50",
      sealConfirmed: true,
      manufacturerConditionsConfirmed: true,
    });
    expect(writes(x)).toEqual([
      {
        path: "/api/v1/thermal",
        action: "mode",
        mode: "extended",
        model: "smart50",
        sealConfirmed: true,
        manufacturerConditionsConfirmed: true,
      },
    ]);
  });
});
