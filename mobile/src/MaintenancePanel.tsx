import React, { useEffect, useState } from "react";
import {
  AppState,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { PiClient, Language } from "./gateway";
import { wearableBridge } from "./wearableBridge";

const labels: Record<string, [string, string]> = {
  kammertemperatur: ["Kammer Ist", "Chamber actual"],
  kerntemperatur: ["Kern Ist", "Core actual"],
  kammertemperatur_soll: ["Kammer Soll", "Chamber target"],
  kerntemperatur_ziel: ["Kern Soll", "Core target"],
  rauch_soll: ["Rauchstärke", "Smoke setting"],
  timer_dauer: ["Timerdauer", "Timer duration"],
  timer_restzeit: ["Restzeit", "Remaining time"],
  timer_laufzeit: ["Laufzeit", "Elapsed time"],
  heizung_freigabe: ["Heizung", "Heating"],
  rauch_freigabe: ["Rauch/Zündung", "Smoke/ignition"],
  konvektion: ["Konvektion", "Convection"],
  luefter: ["Lüfter", "Fan"],
  timer_laeuft: ["Timer läuft", "Timer running"],
  automatik: ["Automatik", "Automatic mode"],
  fahrenheit: ["Fahrenheit", "Fahrenheit"],
};
type Check = { status: "correct" | "different" | "unknown"; display: string };
export function MaintenancePanel({
  client,
  language,
  onChanged,
}: {
  client: PiClient;
  language: Language;
  onChanged: () => void;
}) {
  const de = language === "de";
  const [status, setStatus] = useState<any>(),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  const [now, setNow] = useState(Date.now()),
    [snapshot, setSnapshot] = useState<any>(),
    [checks, setChecks] = useState<Record<string, Check>>({});
  const [channel, setChannel] = useState<"chamber" | "core">("core"),
    [display, setDisplay] = useState("");
  const [search, setSearch] = useState<string>(),
    [found, setFound] = useState<any>();
  async function refresh() {
    try {
      setStatus(await client.maintenance());
    } catch {
      setStatus({ available: false, active: false });
    }
  }
  useEffect(() => {
    let active = true;
    const read = () => {
      if (AppState.currentState !== "active") return;
      void client
        .maintenance()
        .then((value) => {
          if (active) setStatus(value);
        })
        .catch(() => {
          if (active) setStatus({ available: false, active: false });
        });
    };
    read();
    const poll = setInterval(read, 5000),
      clock = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      active = false;
      clearInterval(poll);
      clearInterval(clock);
    };
  }, [client]);
  const text = (g: string, e: string) => (de ? g : e);
  const button = (title: string, action: () => void, disabled = false) => (
    <Pressable
      accessibilityRole="button"
      disabled={busy || disabled}
      onPress={action}
      style={[s.button, (busy || disabled) && s.disabled]}
    >
      <Text style={s.buttonText}>{title}</Text>
    </Pressable>
  );
  async function act(payload: Record<string, unknown>) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await client.maintenance(payload);
      await refresh();
      return result;
    } catch {
      setMessage(
        text(
          "Aktion nicht bestätigt. Bitte Status erneut ablesen; einen Befehl nicht blind wiederholen.",
          "Action not confirmed. Read status again; do not retry a command blindly.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function loadValues() {
    const result = await act({ action: "verification-read" });
    if (result) {
      setSnapshot(result);
      setChecks(
        Object.fromEntries(
          Object.keys(labels).map((key) => [
            key,
            { status: "unknown", display: "" },
          ]),
        ),
      );
    }
  }
  async function compare() {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      let id = search;
      if (!id) {
        id = (await client.maintenance({ action: "search-start", channel }))
          .search;
        setSearch(id);
      }
      const result = await client.maintenance({
        action: "search-sample",
        search: id,
        display,
        adopt: true,
      });
      setFound(result);
      setDisplay("");
      if (result.adopted) {
        setSearch(undefined);
        onChanged();
        setMessage(
          text(
            "Bestätigte Temperaturadresse gespeichert. Werte jetzt erneut mit dem Display vergleichen.",
            "Confirmed temperature address saved. Compare the new readings with the display.",
          ),
        );
      }
    } catch {
      setMessage(
        text(
          "Vergleich nicht möglich. Displaywert mit höchstens einer Nachkommastelle eingeben und Pi-Verbindung prüfen.",
          "Could not compare. Enter the display value with at most one decimal and check the Pi connection.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    try {
      let copied = false;
      if (Platform.OS === "web" && navigator.clipboard) {
        await navigator.clipboard.writeText(status.code);
        copied = true;
      } else if (wearableBridge?.copyMaintenanceCode)
        copied = await wearableBridge.copyMaintenanceCode(status.code);
      setMessage(
        copied
          ? text("Wartungscode kopiert.", "Maintenance code copied.")
          : text(
              "Code lange drücken und kopieren.",
              "Long-press the code to copy it.",
            ),
      );
    } catch {
      setMessage(
        text(
          "Code lange drücken und kopieren.",
          "Long-press the code to copy it.",
        ),
      );
    }
  }
  const active =
    status?.active &&
    typeof status.expiresAt === "number" &&
    status.expiresAt * 1000 > now;
  const remaining = active
    ? Math.max(0, Math.ceil(status.expiresAt - now / 1000))
    : 0;
  return (
    <View style={s.card}>
      <Text style={s.title}>{text("Fernwartung", "Remote maintenance")}</Text>
      <Text style={s.body}>
        {text(
          "Nur bei Bedarf einschalten. Die Person mit dem Wartungscode erhält für diese Sitzung vollen Lese- und Schreibzugriff auf deinen Pi: Dateien, Einstellungen, Programme und Dienste. Einzelne Wartungsaktionen brauchen danach keine weitere Bestätigung. Durchgeführte Änderungen bleiben erhalten.",
          "Enable only when needed. The person with the code receives full read and write access to this Pi for the session: files, settings, programs and services. Individual maintenance actions require no further owner confirmation. Completed changes remain in place.",
        )}
      </Text>
      {!status && (
        <Text style={s.hint}>{text("Pi wird geprüft …", "Checking Pi …")}</Text>
      )}
      {status && !status.available && (
        <>
          <Text style={s.body}>
            {text(
              "Pi-Update für diese Funktion erforderlich.",
              "Update the Pi to use this feature.",
            )}
          </Text>
          <Text selectable style={s.code}>
            sudo drevos-update
          </Text>
        </>
      )}
      {status?.available &&
        !active &&
        button(
          text(
            "Vollzugriff für 15 Minuten freigeben",
            "Allow full access for 15 minutes",
          ),
          () =>
            void act({
              action: "start",
              grant: "full-system-access",
              duration: 900,
            }),
        )}
      {active && (
        <>
          <Text style={s.notice}>
            {text("Vollzugriff freigegeben", "Full access enabled")} ·{" "}
            {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, "0")}
          </Text>
          <Text style={s.body}>
            {status.connected
              ? text("Wartender verbunden: ", "Support connected: ") +
                status.clientLabel
              : status.relayReady
                ? text(
                    "Bereit. Code an den Wartenden weitergeben.",
                    "Ready. Share the code with your supporter.",
                  )
                : text(
                    "Wartungsverbindung wird aufgebaut …",
                    "Opening maintenance connection …",
                  )}
          </Text>
          <Text selectable style={s.code}>
            {status.code}
          </Text>
          {button(
            text("Wartungscode kopieren", "Copy maintenance code"),
            () => void copy(),
            !status.relayReady,
          )}
          {button(
            text("Fernwartung jetzt beenden", "End maintenance now"),
            () => void act({ action: "stop" }),
          )}
          <Text style={s.hint}>
            {text(
              "Keine Registrierung und kein VPN erforderlich. Gib den privaten Code nur einem Wartenden, dem du vertraust. Ablauf oder Beenden schließen den Zugang und beenden laufende Wartungsbefehle.",
              "No registration or VPN required. Give this private code only to a supporter you trust. Expiry or ending the session closes access and stops running maintenance commands.",
            )}
          </Text>
        </>
      )}
      {status?.available && (
        <>
          <View style={s.divider} />
          <Text style={s.title}>
            {text(
              "Werte mit dem Display vergleichen",
              "Compare readings with the display",
            )}
          </Text>
          <Text style={s.body}>
            {text(
              "Alle unterstützten Werte ablesen und für jeden markieren, ob er stimmt, abweicht oder nicht prüfbar ist. Abweichende Displaywerte können eingetragen werden.",
              "Read all supported values and mark each as correct, different or not checkable. You can enter the actual display value for differences.",
            )}
          </Text>
          {button(
            text("Werte jetzt ablesen", "Read values now"),
            () => void loadValues(),
          )}
          {snapshot && (
            <>
              <Text style={s.hint}>
                {text("Abgelesen: ", "Read at: ")}
                {new Date(snapshot.observedAt * 1000).toLocaleTimeString(
                  language,
                )}
              </Text>
              {!snapshot.available ? (
                <Text style={s.notice}>
                  {text(
                    "Ofenwerte nicht verfügbar. Verbindung vor dem Vergleich prüfen.",
                    "Oven readings unavailable. Check the connection before comparing.",
                  )}
                </Text>
              ) : (
                Object.entries(labels).map(([field, label]) => (
                  <View key={field} style={s.row}>
                    <Text style={s.body}>
                      {label[de ? 0 : 1]}:{" "}
                      <Text style={s.value}>
                        {typeof snapshot.values[field] === "boolean"
                          ? snapshot.values[field]
                            ? text("EIN", "ON")
                            : text("AUS", "OFF")
                          : String(snapshot.values[field] ?? "—")}
                      </Text>
                    </Text>
                    <View style={s.choices}>
                      {(["correct", "different", "unknown"] as const).map(
                        (value, i) => (
                          <Pressable
                            key={value}
                            accessibilityRole="radio"
                            accessibilityState={{
                              checked: checks[field]?.status === value,
                            }}
                            disabled={busy}
                            onPress={() =>
                              setChecks((old) => ({
                                ...old,
                                [field]: { ...old[field], status: value },
                              }))
                            }
                            style={[
                              s.choice,
                              checks[field]?.status === value && s.chosen,
                            ]}
                          >
                            <Text style={s.choiceText}>
                              {
                                [
                                  text("Stimmt", "Correct"),
                                  text("Weicht ab", "Different"),
                                  text("Nicht prüfbar", "Not checkable"),
                                ][i]
                              }
                            </Text>
                          </Pressable>
                        ),
                      )}
                    </View>
                    {checks[field]?.status === "different" && (
                      <TextInput
                        accessibilityLabel={
                          label[de ? 0 : 1] +
                          text(" Displaywert", " display value")
                        }
                        placeholder={text(
                          "Tatsächlicher Displaywert",
                          "Actual display value",
                        )}
                        placeholderTextColor="#a9b4b9"
                        maxLength={64}
                        value={checks[field]?.display ?? ""}
                        onChangeText={(value) =>
                          setChecks((old) => ({
                            ...old,
                            [field]: { ...old[field], display: value },
                          }))
                        }
                        style={s.input}
                      />
                    )}
                  </View>
                ))
              )}
              {snapshot.available &&
                button(
                  text("Vergleich lokal speichern", "Save comparison locally"),
                  () =>
                    void act({
                      action: "verification-save",
                      snapshot: snapshot.id,
                      checks,
                    }).then((r) => {
                      if (r)
                        setMessage(
                          text(
                            "Vergleich gespeichert. Die Bedienfreigabe bleibt unverändert.",
                            "Comparison saved. Oven control permission is unchanged.",
                          ),
                        );
                    }),
                )}
            </>
          )}
          <View style={s.divider} />
          <Text style={s.title}>
            {text("Temperaturadresse finden", "Find temperature address")}
          </Text>
          <Text style={s.body}>
            {text(
              "Suche in D300–D319. Tatsächlichen Displaywert eingeben, Fühlertemperatur verändern und neue Displaywerte vergleichen. Ein eindeutiger Treffer nach mindestens drei unterschiedlichen Vergleichswerten wird bei ruhendem Ofen als Leseadresse übernommen.",
              "Search D300–D319. Enter the actual display value, change the probe temperature and compare new display values. A unique match after at least three different comparisons is adopted as the read address while the oven is idle.",
            )}
          </Text>
          <View style={s.choices}>
            {(["chamber", "core"] as const).map((value) => (
              <Pressable
                key={value}
                disabled={busy}
                accessibilityRole="radio"
                accessibilityState={{ checked: channel === value }}
                onPress={() => {
                  setChannel(value);
                  setSearch(undefined);
                  setFound(undefined);
                  setDisplay("");
                }}
                style={[s.choice, channel === value && s.chosen]}
              >
                <Text style={s.choiceText}>
                  {value === "core"
                    ? text("Kern", "Core")
                    : text("Kammer", "Chamber")}
                </Text>
              </Pressable>
            ))}
          </View>
          <TextInput
            accessibilityLabel={text(
              "Tatsächliche Displaytemperatur",
              "Actual display temperature",
            )}
            placeholder={text(
              "Zum Beispiel −2,2 oder 52,5",
              "For example -2.2 or 52.5",
            )}
            placeholderTextColor="#a9b4b9"
            autoCorrect={false}
            value={display}
            maxLength={8}
            onChangeText={setDisplay}
            style={s.input}
          />
          {button(
            text("Displaywert vergleichen", "Compare display value"),
            () => void compare(),
            !display.trim(),
          )}
          {found && (
            <Text style={s.body}>
              {text("Vergleiche: ", "Comparisons: ")}
              {found.comparisons}
              {"\n"}
              {found.adopted
                ? text("Übernommen: ", "Adopted: ") + "D" + found.register
                : found.adoptError === "channel_conflict"
                  ? text(
                      "Treffer bestätigt. Bitte auch den anderen Fühler suchen, damit beide Leseadressen eindeutig zugeordnet werden.",
                      "Match confirmed. Search the other probe too so both read addresses can be assigned uniquely.",
                    )
                  : found.adoptError === "oven_not_idle"
                    ? text(
                        "Treffer gefunden. Übernahme erst bei ausgeschalteter Heizung, Rauch und Timer im Handbetrieb.",
                        "Match found. Adoption requires heating, smoke and timer off and manual mode.",
                      )
                    : text("Kandidaten: ", "Candidates: ") +
                      (found.candidates?.length
                        ? found.candidates
                            .map((n: number) => "D" + n)
                            .join(", ")
                        : text("kein passender Wert", "no matching value"))}
            </Text>
          )}
        </>
      )}
      {!!message && (
        <Text accessibilityRole="alert" style={s.notice}>
          {message}
        </Text>
      )}
    </View>
  );
}
const s = StyleSheet.create({
  card: {
    gap: 12,
    padding: 16,
    backgroundColor: "#1c2226",
    borderRadius: 16,
    marginTop: 16,
  },
  title: { fontSize: 21, fontWeight: "700", color: "#f5f1ea" },
  body: { fontSize: 15, lineHeight: 22, color: "#dce2e5" },
  hint: { fontSize: 13, lineHeight: 19, color: "#a9b4b9" },
  notice: { color: "#ffad62", fontSize: 15, lineHeight: 22 },
  code: {
    color: "#ffad62",
    fontFamily: "monospace",
    fontSize: 16,
    lineHeight: 25,
    padding: 12,
    backgroundColor: "#101315",
    borderRadius: 10,
  },
  button: {
    backgroundColor: "#ffad62",
    padding: 13,
    borderRadius: 12,
    minHeight: 46,
    justifyContent: "center",
  },
  buttonText: {
    textAlign: "center",
    fontWeight: "700",
    color: "#101315",
    fontSize: 15,
  },
  disabled: { opacity: 0.4 },
  divider: { height: 1, backgroundColor: "#45535b", marginVertical: 10 },
  row: { gap: 8, paddingVertical: 8 },
  value: { fontWeight: "700", color: "#ffad62" },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  choice: {
    borderWidth: 1,
    borderColor: "#45535b",
    padding: 9,
    borderRadius: 9,
  },
  chosen: { backgroundColor: "#765135", borderColor: "#ffad62" },
  choiceText: { fontSize: 13, color: "#f5f1ea" },
  input: {
    borderWidth: 1,
    borderColor: "#45535b",
    borderRadius: 10,
    padding: 12,
    color: "#fff",
    backgroundColor: "#101315",
    fontSize: 16,
  },
});
