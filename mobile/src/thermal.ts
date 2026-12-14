import type { Command } from "./model";

export const THERMAL_MODELS = ["smart20", "smart30", "smart50"] as const;
export type ThermalModel = (typeof THERMAL_MODELS)[number];
export type ThermalStatus = {
  version: 1;
  mode: "standard" | "extended";
  maxChamberC: 120 | 150;
  revision: string;
  supportedModels: ThermalModel[];
};
export type ThermalModeRequest =
  | { action: "mode"; mode: "standard" }
  | {
      action: "mode";
      mode: "extended";
      model: ThermalModel;
      sealConfirmed: true;
      manufacturerConditionsConfirmed: true;
    };
export type ThermalConfirmation = (
  step: 1 | 2,
  command: Command,
  signal?: AbortSignal,
  chamberTarget?: number,
) => Promise<boolean>;

export function thermalStatus(value: any): ThermalStatus {
  if (
    value?.version !== 1 ||
    !["standard", "extended"].includes(value.mode) ||
    value.maxChamberC !== (value.mode === "extended" ? 150 : 120) ||
    typeof value.revision !== "string" ||
    !value.revision ||
    value.revision.length > 128 ||
    !Array.isArray(value.supportedModels) ||
    value.supportedModels.some(
      (m: unknown) => !THERMAL_MODELS.includes(m as ThermalModel),
    )
  )
    throw Error("thermal-status");
  return value;
}
