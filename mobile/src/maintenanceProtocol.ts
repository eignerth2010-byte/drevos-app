import { gcm } from "@noble/ciphers/aes.js";
import { fromByteArray, toByteArray } from "base64-js";
import { hexBytes, Direction } from "./cloud-protocol";

const alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
export type MaintenanceKeys = {
  code: string;
  expiresAt: number;
  room: string;
  auth: string;
  key: string;
};
export function decodeMaintenanceCode(code: string, now = Date.now() / 1000) {
  const compact = code.toUpperCase().replace(/[\s-]/g, "");
  if (code.length > 80 || !/^DVS1[0-9A-HJKMNP-TV-Z]{32}$/.test(compact))
    throw Error("maintenance-code");
  let buffer = 0,
    bits = 0;
  const bytes: number[] = [];
  for (const char of compact.slice(4)) {
    const value = alphabet.indexOf(char);
    if (value < 0) throw Error("maintenance-code");
    buffer = (buffer << 5) | value;
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buffer >>> bits) & 255);
      buffer &= (1 << bits) - 1;
    }
  }
  if (bytes.length !== 20 || bits !== 0) throw Error("maintenance-code");
  const payload = Uint8Array.from(bytes);
  const expiresAt = new DataView(payload.buffer).getUint32(0, false);
  if (!(expiresAt > now && expiresAt - now <= 1830))
    throw Error("maintenance-expired");
  return {
    payload,
    expiresAt,
    code: "DVS1-" + compact.slice(4).match(/.{4}/g)!.join("-"),
  };
}
export async function maintenanceKeys(
  code: string,
  digest: (text: string) => Promise<string>,
  now = Date.now() / 1000,
): Promise<MaintenanceKeys> {
  const decoded = decodeMaintenanceCode(code, now);
  const hex = Array.from(decoded.payload, (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  const hashes = await Promise.all(
    ["room", "auth", "key"].map((label) =>
      digest("drevos-support:1:" + label + ":" + hex),
    ),
  );
  if (hashes.some((h) => !/^[a-f0-9]{64}$/.test(h)))
    throw Error("maintenance-key");
  return {
    code: decoded.code,
    expiresAt: decoded.expiresAt,
    room: hashes[0].slice(0, 32),
    auth: hashes[1],
    key: hashes[2],
  };
}
export function sealMaintenance(
  keys: MaintenanceKeys,
  direction: Direction,
  message: unknown,
  nonce: Uint8Array,
) {
  const plain = new TextEncoder().encode(JSON.stringify(message));
  if (nonce.length !== 12 || plain.length > 12000)
    throw Error("maintenance-packet");
  const aad = new TextEncoder().encode(
    `drevos-support:1:${keys.room}:${direction}`,
  );
  return JSON.stringify({
    v: 1,
    n: fromByteArray(nonce),
    c: fromByteArray(gcm(hexBytes(keys.key), nonce, aad).encrypt(plain)),
  });
}
export function openMaintenance(
  keys: MaintenanceKeys,
  direction: Direction,
  packet: string,
): any {
  if (packet.length > 20000) throw Error("maintenance-packet");
  const p = JSON.parse(packet);
  if (
    p?.v !== 1 ||
    Object.keys(p).sort().join(",") !== "c,n,v" ||
    typeof p.n !== "string" ||
    typeof p.c !== "string"
  )
    throw Error("maintenance-packet");
  const nonce = toByteArray(p.n),
    encrypted = toByteArray(p.c);
  if (nonce.length !== 12 || encrypted.length < 16 || encrypted.length > 12016)
    throw Error("maintenance-packet");
  const aad = new TextEncoder().encode(
    `drevos-support:1:${keys.room}:${direction}`,
  );
  const result = JSON.parse(
    new TextDecoder().decode(
      gcm(hexBytes(keys.key), nonce, aad).decrypt(encrypted),
    ),
  );
  if (!result || typeof result !== "object" || Array.isArray(result))
    throw Error("maintenance-packet");
  return result;
}
