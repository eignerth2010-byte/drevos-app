import configuration from "../app.json";

export const APP_VERSION = configuration.expo.version;
export const ANDROID_VERSION_CODE = configuration.expo.android.versionCode;
export const PROJECT_AUTHOR = "Thomas Eigner";
export const DONATION_URL =
  "https://www.paypal.com/donate/?hosted_button_id=GSMP9644VUY8C";
export const PROJECT_URL = "https://github.com/eignerth2010-byte/drevos-app";
export const UPDATE_MANIFEST_URL =
  "https://raw.githubusercontent.com/eignerth2010-byte/drevos-app/main/mobile/public/android-update.json";

type Language = "de" | "en";
const RELEASE_NOTES = {
  common: {
    de: [
      "Optionaler erweiterter Temperaturmodus bis 150 °C für passend ausgerüstete Smart 20/30/50. Herstellerbedingungen und bereits eingebaute hitzebeständige Ersatz-Türdichtung ausdrücklich bestätigen. Standard bleibt 120 °C.",
      "Im erweiterten Modus den Moduswechsel einmal, jede Kammer-Sollwertübernahme und jeden Heizungsstart zweimal bestätigen. Der Moduswechsel startet nichts. Heizung AUS bleibt ohne zusätzliche Abfrage möglich.",
      "Zuerst den Pi auf Gateway 0.3.0 aktualisieren. Nach einem Neustart gilt wieder Standard; die eigenständig arbeitende Ofensteuerung wird dadurch nicht ausgeschaltet oder zurückgesetzt.",
      "Nutzung des erweiterten Modus auf eigene Gefahr. Für Schäden wird, soweit gesetzlich zulässig, keine Haftung übernommen.",
    ],
    en: [
      "Optional extended temperature mode up to 150 °C for appropriately equipped Smart 20/30/50 ovens. Explicitly acknowledge manufacturer conditions and an already fitted heat-resistant replacement door seal. Standard remains 120 °C.",
      "In extended mode confirm a mode change once, each chamber target and each heating start twice. Changing mode starts nothing. Heating OFF needs no additional confirmation.",
      "Update the Pi to gateway 0.3.0 first. A gateway restart restores standard permissions; it does not stop or reset the independently running oven controller.",
      "Use extended mode at your own risk. Liability for damage is excluded to the extent permitted by law.",
    ],
  },
  android: {
    de: [
      "Android-Handy-App: neue Temperaturbedienung mit geschützten Bestätigungen. Über die vorhandene App installieren, damit die Kopplung erhalten bleibt.",
      "Wear OS erhält keine pauschale 150-°C-Freigabe. Geschützte Änderungen im erweiterten Modus über die Handy-App ausführen. Android Auto bleibt eine reine Statusanzeige.",
    ],
    en: [
      "Android phone app: new temperature controls with protected confirmations. Install over the existing app to retain pairing.",
      "Wear OS has no unrestricted 150 °C permission. Use the phone app for protected extended-mode actions. Android Auto remains a read-only status display.",
    ],
  },
  ios: {
    de: [
      "iPhone-App: dieselbe neue Temperaturbedienung. Für die native Installation den aktuellen Build mit deinem Apple-Team signieren.",
      "Apple Watch erhält keine pauschale 150-°C-Freigabe. Geschützte Änderungen im erweiterten Modus über das iPhone ausführen. CarPlay bleibt eine reine Statusanzeige.",
    ],
    en: [
      "iPhone app: the same new temperature controls. Sign the current native build with your Apple team before installation.",
      "Apple Watch has no unrestricted 150 °C permission. Use the iPhone for protected extended-mode actions. CarPlay remains a read-only status display.",
    ],
  },
};

export function releaseNotesFor(
  platform: string,
  language: Language,
): string[] {
  const native =
    platform === "android" || platform === "ios"
      ? RELEASE_NOTES[platform][language]
      : [];
  return [...native, ...RELEASE_NOTES.common[language]];
}

export function appPlatformName(platform: string, language: Language): string {
  if (platform === "android")
    return language === "de" ? "Android-App" : "Android app";
  if (platform === "ios")
    return language === "de" ? "iPhone-App" : "iPhone app";
  if (platform === "web") return "Web-App";
  return language === "de" ? "Eigenständige App" : "Standalone app";
}
