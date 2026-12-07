import React, { useEffect, useRef, useState } from "react";
import {
  AppState,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as Crypto from "expo-crypto";
import { Language } from "./gateway";
import { maintenanceKeys } from "./maintenanceProtocol";
import { MaintenanceClient } from "./maintenanceClient";
import relayConfiguration from "../public/maintenance-relay.json";

export function MaintenanceConsole({ language }: { language: Language }) {
  const de = language === "de",
    text = (g: string, e: string) => (de ? g : e);
  const connection = useRef<MaintenanceClient | null>(null);
  const [code, setCode] = useState(""),
    [relay, setRelay] = useState(relayConfiguration.relay),
    [advanced, setAdvanced] = useState(false);
  const [info, setInfo] = useState<any>(),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  const [command, setCommand] = useState(""),
    [output, setOutput] = useState(""),
    [job, setJob] = useState<string>(),
    [cursor, setCursor] = useState(0);
  const [running, setRunning] = useState(false),
    [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    const sub = AppState.addEventListener("change", (state) => {
      if (state !== "active") connection.current?.suspend();
    });
    return () => {
      clearInterval(timer);
      sub.remove();
      connection.current?.close();
      connection.current = null;
    };
  }, []);
  useEffect(() => {
    if (info && now / 1000 >= info.expiresAt) {
      connection.current?.close();
      connection.current = null;
      setInfo(undefined);
      setJob(undefined);
      setRunning(false);
      setMessage(
        text("Wartungsfreigabe abgelaufen.", "Maintenance access expired."),
      );
    }
  }, [now, info]);
  useEffect(() => {
    if (!job || !running) return;
    let active = true,
      reading = false,
      position = 0;
    const read = async () => {
      if (reading || !connection.current || AppState.currentState !== "active")
        return;
      reading = true;
      try {
        const result = await connection.current.job(job, position);
        if (!active) return;
        if (
          typeof result.output !== "string" ||
          typeof result.cursor !== "number"
        )
          throw Error();
        setOutput((old) =>
          (old + (result.truncated ? "\n[…]\n" : "") + result.output).slice(
            -32768,
          ),
        );
        setCursor(result.cursor);
        position = result.cursor;
        if (result.done && !result.hasMore) {
          setRunning(false);
          setMessage(
            text(
              "Befehl beendet. Rückgabewert: ",
              "Command finished. Exit code: ",
            ) + String(result.exitCode),
          );
        }
      } catch {
        if (active)
          setMessage(
            text(
              "Status nicht erreichbar. Ausführung nicht automatisch wiederholen.",
              "Status unreachable. Do not retry the command automatically.",
            ),
          );
      } finally {
        reading = false;
      }
    };
    void read();
    const timer = setInterval(() => void read(), 1000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [job, running]);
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
  async function connect() {
    if (busy) return;
    setBusy(true);
    setMessage("");
    let client: MaintenanceClient | undefined;
    try {
      const keys = await maintenanceKeys(code, (value) =>
        Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, value),
      );
      client = new MaintenanceClient(keys, relay);
      const result = await client.hello("Drevos Support");
      if (
        result?.access !== "full-system" ||
        typeof result.expiresAt !== "number" ||
        typeof result.gatewayId !== "string"
      )
        throw Error();
      connection.current?.close();
      connection.current = client;
      setInfo(result);
      setCode("");
      setOutput("");
      setJob(undefined);
    } catch {
      client?.close();
      setMessage(
        text(
          "Verbindung nicht möglich. Code, Ablaufzeit und aktive Freigabe am Pi prüfen.",
          "Could not connect. Check the code, expiry and active Pi grant.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function run() {
    if (!connection.current || busy || running || !command.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await connection.current.run(command, 600);
      if (typeof result.job !== "string") throw Error();
      setJob(result.job);
      setCursor(0);
      setOutput("");
      setRunning(true);
      setCommand("");
    } catch {
      setMessage(
        text(
          "Ausführung nicht bestätigt. Mit „Status prüfen“ nach einem laufenden Befehl suchen; nicht blind erneut ausführen.",
          "Execution not confirmed. Use Check status to find a running command; do not retry blindly.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function status() {
    if (!connection.current || busy) return;
    setBusy(true);
    try {
      const result = await connection.current.status();
      const previous = result.jobs?.[0];
      if (previous?.id) {
        setJob(previous.id);
        setCursor(0);
        setOutput("");
        setRunning(true);
      } else
        setMessage(
          text(
            "Kein Wartungsbefehl vorhanden.",
            "No maintenance command present.",
          ),
        );
    } catch {
      setMessage(
        text(
          "Wartungszugang nicht erreichbar.",
          "Maintenance connection unavailable.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <View style={s.card}>
      <Text style={s.title}>
        {text("Als Wartender verbinden", "Connect as supporter")}
      </Text>
      {!info ? (
        <>
          <Text style={s.body}>
            {text(
              "Der Besitzer aktiviert „Fernwartung“ am Pi oder in seiner App und gibt dir seinen privaten, kurz gültigen Wartungscode. Du brauchst dafür kein Konto.",
              "The owner enables Remote maintenance on the Pi or in their app and gives you the private, short-lived code. No account is needed.",
            )}
          </Text>
          <TextInput
            accessibilityLabel={text(
              "Privater Wartungscode",
              "Private maintenance code",
            )}
            placeholder="DVS1-…"
            placeholderTextColor="#a9b4b9"
            secureTextEntry
            autoCorrect={false}
            autoCapitalize="characters"
            autoComplete="off"
            maxLength={80}
            value={code}
            onChangeText={setCode}
            style={s.input}
          />
          {button(
            text("Mit Wartungscode verbinden", "Connect with maintenance code"),
            () => void connect(),
            !code.trim(),
          )}
          {button(text("Serveradresse anzeigen", "Show server address"), () =>
            setAdvanced((v) => !v),
          )}
          {advanced && (
            <TextInput
              accessibilityLabel={text("Wartungsserver", "Maintenance relay")}
              value={relay}
              autoCorrect={false}
              autoCapitalize="none"
              onChangeText={setRelay}
              style={s.input}
            />
          )}
        </>
      ) : (
        <>
          <Text style={s.notice}>
            {text("Vollzugriff: ", "Full access: ")}
            {info.name} ·{" "}
            {Math.max(0, Math.ceil((info.expiresAt - now / 1000) / 60))} min
          </Text>
          <Text style={s.body}>
            {text(
              "Wartungsbefehle laufen auf diesem Pi mit Systemrechten. Der Besitzer muss einzelne Aktionen nicht erneut bestätigen. Displaywerte können zum Vergleich erfragt werden.",
              "Maintenance commands run on this Pi with system privileges. The owner does not need to approve individual actions again. Ask for display values when comparison is needed.",
            )}
          </Text>
          <TextInput
            accessibilityLabel={text("Wartungsbefehl", "Maintenance command")}
            multiline
            autoCorrect={false}
            autoCapitalize="none"
            maxLength={4096}
            value={command}
            onChangeText={setCommand}
            style={[s.input, s.command]}
            placeholder={text(
              "Wartungsbefehl eingeben",
              "Enter maintenance command",
            )}
            placeholderTextColor="#a9b4b9"
          />
          {button(
            running
              ? text("Befehl läuft …", "Command running …")
              : text("Auf dem Pi ausführen", "Run on the Pi"),
            () => void run(),
            running || !command.trim(),
          )}
          {button(text("Status prüfen", "Check status"), () => void status())}
          {running &&
            job &&
            button(
              text("Laufenden Befehl stoppen", "Stop running command"),
              () =>
                void connection.current
                  ?.cancel(job, cursor)
                  .then(() =>
                    setMessage(
                      text("Abbruch angefordert.", "Cancellation requested."),
                    ),
                  )
                  .catch(() =>
                    setMessage(
                      text(
                        "Abbruch nicht bestätigt.",
                        "Cancellation not confirmed.",
                      ),
                    ),
                  ),
            )}
          {!!output && (
            <Text selectable style={s.output}>
              {output}
            </Text>
          )}
          {button(
            text("Wartungsverbindung trennen", "Disconnect support connection"),
            () => {
              connection.current?.close();
              connection.current = null;
              setInfo(undefined);
              setJob(undefined);
              setRunning(false);
              setOutput("");
              setMessage(
                text(
                  "Verbindung getrennt. Der Besitzer kann die Freigabe am Pi beenden; sie läuft spätestens automatisch ab.",
                  "Disconnected. The owner can end the grant on the Pi; it also expires automatically.",
                ),
              );
            },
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
    padding: 18,
    backgroundColor: "#1c2226",
    borderRadius: 16,
    marginTop: 16,
  },
  title: { fontSize: 21, fontWeight: "700", color: "#f5f1ea" },
  body: { fontSize: 15, lineHeight: 22, color: "#dce2e5" },
  notice: { color: "#ffad62", fontSize: 15, lineHeight: 22 },
  input: {
    borderWidth: 1,
    borderColor: "#45535b",
    borderRadius: 10,
    padding: 12,
    color: "#fff",
    backgroundColor: "#101315",
    fontSize: 16,
  },
  command: {
    minHeight: 100,
    fontFamily: "monospace",
    textAlignVertical: "top",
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
  output: {
    fontSize: 13,
    fontFamily: "monospace",
    lineHeight: 19,
    color: "#dce2e5",
    backgroundColor: "#101315",
    padding: 10,
    borderRadius: 10,
  },
});
