import React, { useEffect, useRef, useState } from "react";
import {
  AppState,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { ConnectionError, Language, PiClient } from "./gateway";
import { THERMAL_MODELS, ThermalModel, ThermalStatus } from "./thermal";

export function ThermalPanel({
  client,
  language,
  disabled,
  revision,
  onBusy,
  onChanged,
}: {
  client: PiClient;
  language: Language;
  disabled: boolean;
  revision: unknown;
  onBusy: (busy: boolean) => void;
  onChanged: () => void;
}) {
  const [status, setStatus] = useState<ThermalStatus | null>(null);
  const [opened, setOpened] = useState(false);
  const [model, setModel] = useState<ThermalModel | null>(null);
  const [seal, setSeal] = useState(false),
    [conditions, setConditions] = useState(false);
  const [pending, setPending] = useState(false),
    [message, setMessage] = useState("");
  const [refresh, setRefresh] = useState(0);
  const write = useRef<AbortController | null>(null);
  const text = (de: string, en: string) => (language === "de" ? de : en);
  useEffect(() => {
    const controller = new AbortController();
    setStatus(null);
    client
      .thermal(controller.signal)
      .then(setStatus)
      .catch((error) => {
        if (!controller.signal.aborted)
          setMessage(
            error instanceof ConnectionError && error.code === "profile"
              ? text(
                  "Für den erweiterten Modus zuerst die Pi-Software aktualisieren.",
                  "Update the Pi software first to use extended mode.",
                )
              : text(
                  "Modus konnte nicht vom Pi gelesen werden.",
                  "Could not read the mode from the Pi.",
                ),
          );
      });
    return () => controller.abort();
  }, [client, revision, language, refresh]);
  useEffect(() => {
    const listener = AppState.addEventListener("change", (state) => {
      if (state !== "active") {
        write.current?.abort();
        setOpened(false);
      }
    });
    const cancel = () => {
      write.current?.abort();
      setOpened(false);
    };
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", cancel);
      window.addEventListener("offline", cancel);
      window.addEventListener("pagehide", cancel);
    }
    return () => {
      listener.remove();
      write.current?.abort();
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", cancel);
        window.removeEventListener("offline", cancel);
        window.removeEventListener("pagehide", cancel);
      }
    };
  }, []);
  const entering = status?.mode !== "extended";
  const permitted =
    !entering ||
    (!!model &&
      !!status?.supportedModels.includes(model) &&
      seal &&
      conditions);
  const button = (label: string, action: () => void, blocked = false) => (
    <Pressable
      accessibilityRole="button"
      disabled={blocked}
      onPress={action}
      style={[s.button, blocked && s.disabled]}
    >
      <Text style={s.buttonText}>{label}</Text>
    </Pressable>
  );
  async function changeMode() {
    if (disabled || pending || !status || !permitted) return;
    const controller = new AbortController();
    write.current = controller;
    setPending(true);
    onBusy(true);
    setOpened(false);
    setMessage("");
    try {
      const next = await client.setThermalMode(
        entering
          ? {
              action: "mode",
              mode: "extended",
              model: model!,
              sealConfirmed: true,
              manufacturerConditionsConfirmed: true,
            }
          : { action: "mode", mode: "standard" },
        controller.signal,
      );
      if (!controller.signal.aborted) {
        setStatus(next);
        onChanged();
      }
    } catch (error) {
      if (!controller.signal.aborted)
        setMessage(
          error instanceof ConnectionError && error.code === "permission"
            ? text(
                "Moduswechsel abgelehnt. Heizung ausschalten; für den Standardmodus den Kammer-Sollwert zuerst auf höchstens 120 °C setzen. Nur im manuellen Celsiusbetrieb wechseln.",
                "Mode change refused. Turn heat off; lower the chamber target to at most 120 °C before returning to standard. Switch modes only in manual Celsius operation.",
              )
            : text(
                "Moduswechsel nicht bestätigt. Zustand erneut vom Pi lesen; es wird nichts automatisch wiederholt.",
                "Mode change not confirmed. Read the Pi state again; nothing is retried automatically.",
              ),
        );
    } finally {
      setPending(false);
      write.current = null;
      onBusy(false);
    }
  }
  return (
    <View style={s.panel}>
      <Text style={s.title}>{text("Temperaturmodus", "Temperature mode")}</Text>
      <Text style={s.body}>
        {status
          ? status.mode === "extended"
            ? text("Erweitert · bis 150 °C", "Extended · up to 150 °C")
            : text("Standard · bis 120 °C", "Standard · up to 120 °C")
          : "—"}
      </Text>
      <Text style={s.body}>
        {text(
          "Standard bleibt unverändert. Der erweiterte Modus ist ausschließlich für passend ausgerüstete Drevos Smart 20, 30 und 50 bestimmt. Nach einem Neustart des Pi-Dienstes gilt wieder Standard; ein laufender Ofen wird dadurch nicht abgeschaltet.",
          "Standard operation stays unchanged. Extended mode is only for appropriately equipped Drevos Smart 20, 30 and 50 ovens. Restarting the Pi service returns to standard mode; this does not shut down an already running oven.",
        )}
      </Text>
      {button(
        entering
          ? text("Erweiterten Modus aktivieren", "Enable extended mode")
          : text("Zum Standardmodus wechseln", "Return to standard mode"),
        () => {
          setModel(null);
          setSeal(false);
          setConditions(false);
          setOpened(true);
        },
        disabled || pending || !status,
      )}
      {!!message && (
        <Text accessibilityRole="alert" style={s.warning}>
          {message}
        </Text>
      )}
      {!status &&
        button(
          text("Modus erneut lesen", "Read mode again"),
          () => {
            setMessage("");
            setRefresh((v) => v + 1);
          },
          disabled || pending,
        )}
      <Modal
        visible={opened}
        transparent
        animationType="fade"
        onRequestClose={() => setOpened(false)}
      >
        <View style={s.shade}>
          <ScrollView
            style={s.dialog}
            contentContainerStyle={s.dialogContent}
            accessibilityViewIsModal
          >
            <Text style={s.title}>
              {text("Moduswechsel bestätigen", "Confirm mode change")}
            </Text>
            {entering ? (
              <>
                <Text style={s.warning}>
                  {text(
                    "Bis 150 °C nur nach Erfüllung der Herstellervorgaben verwenden. Der Ofen muss eine dafür geeignete, hitzebeständigere Ersatz-Türdichtung besitzen. Nutzung auf eigene Gefahr; für Schäden wird, soweit gesetzlich zulässig, keine Haftung übernommen.",
                    "Use up to 150 °C only after meeting the manufacturer's requirements. The oven must have a suitable, more heat-resistant replacement door seal. Use at your own risk; liability for damage is excluded to the extent permitted by law.",
                  )}
                </Text>
                <Text style={s.body}>
                  {text("Meine Geräteausführung:", "My oven model:")}
                </Text>
                {(status?.supportedModels ?? THERMAL_MODELS).map((m) => (
                  <Pressable
                    key={m}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: model === m }}
                    onPress={() => setModel(m)}
                    style={s.choice}
                  >
                    <Text style={s.body}>
                      {model === m ? "◉" : "○"} Drevos Smart {m.slice(5)}
                    </Text>
                  </Pressable>
                ))}
                <Pressable
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: seal }}
                  onPress={() => setSeal((v) => !v)}
                  style={s.choice}
                >
                  <Text style={s.body}>
                    {seal ? "☑" : "☐"}{" "}
                    {text(
                      "Die für 150 °C geeignete Ersatz-Türdichtung ist bereits eingebaut.",
                      "The replacement door seal suitable for 150 °C is already fitted.",
                    )}
                  </Text>
                </Pressable>
                <Pressable
                  accessibilityRole="checkbox"
                  accessibilityState={{ checked: conditions }}
                  onPress={() => setConditions((v) => !v)}
                  style={s.choice}
                >
                  <Text style={s.body}>
                    {conditions ? "☑" : "☐"}{" "}
                    {text(
                      "Die Herstellervorgaben und alle erforderlichen Umrüstungen für mein Gerät sind erfüllt.",
                      "The manufacturer's requirements and all necessary upgrades for my oven have been completed.",
                    )}
                  </Text>
                </Pressable>
                <Text style={s.body}>
                  {text(
                    "Anschließend erfordert jede Übernahme des Kammer-Sollwerts und jeder Heizungsstart zwei getrennte Bestätigungen. Hierdurch wird nichts aufgeheizt.",
                    "Each chamber target change and heat start will then require two separate confirmations. This mode change does not start heating.",
                  )}
                </Text>
              </>
            ) : (
              <Text style={s.body}>
                {text(
                  "Zum Standardmodus bis 120 °C zurückkehren? Heizung zuvor ausschalten und den Kammer-Sollwert auf höchstens 120 °C setzen. Der Moduswechsel verändert keine SPS-Werte.",
                  "Return to standard mode up to 120 °C? Turn heat off and lower the chamber target to at most 120 °C first. Changing mode does not change PLC values.",
                )}
              </Text>
            )}
            {button(
              text("Moduswechsel bestätigen", "Confirm mode change"),
              () => void changeMode(),
              !permitted || disabled || pending,
            )}
            {button(text("Abbrechen", "Cancel"), () => setOpened(false))}
          </ScrollView>
        </View>
      </Modal>
    </View>
  );
}
const s = StyleSheet.create({
  panel: {
    backgroundColor: "#1c2226",
    borderRadius: 18,
    borderWidth: 1,
    borderColor: "#343f45",
    padding: 20,
    gap: 16,
  },
  title: { color: "#f5f1ea", fontSize: 22, fontWeight: "700" },
  body: { color: "#c2cbd0", fontSize: 15, lineHeight: 23 },
  warning: { color: "#ffb0a4", fontSize: 14, lineHeight: 22 },
  button: {
    backgroundColor: "#ffad62",
    minHeight: 48,
    borderRadius: 10,
    padding: 14,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: { color: "#21180f", fontWeight: "700", textAlign: "center" },
  disabled: { opacity: 0.4 },
  shade: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,.8)",
    justifyContent: "center",
    padding: 24,
  },
  dialog: {
    maxHeight: "92%",
    alignSelf: "center",
    width: "100%",
    maxWidth: 480,
    backgroundColor: "#1c2226",
    borderRadius: 18,
  },
  dialogContent: { padding: 24, gap: 16 },
  choice: {
    padding: 10,
    borderWidth: 1,
    borderColor: "#61717a",
    borderRadius: 10,
    minHeight: 44,
  },
});
