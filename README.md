# Drevos App

**Erweiterter Temperaturmodus:** Standard bleibt 120 °C. Bis 150 °C nur für entsprechend ausgerüstete Smart 20/30/50 mit erfüllten Herstellerbedingungen und hitzebeständiger Ersatz-Türdichtung. [Voraussetzungen und Bestätigungen](docs/EXTENDED-TEMPERATURE.de.md).

**Remote maintenance and D300–D319 verification (0.7.0 / Pi 0.2.0):** [Simple setup and update guide](docs/MAINTENANCE.en.md). Owner-activated temporary full access, no extra account or VPN.


**Watches, Android Auto & CarPlay (0.6.0 preview):** [Compatibility, pairing and controls](docs/WATCH-AND-CARPLAY.en.md).

**[Rezepte ohne weitere App-Updates / Shared recipe catalog](docs/ONLINE-RECIPES.de.md)** · **[English](docs/ONLINE-RECIPES.en.md)**

**Neu: [40 Rezepte und eigene Rezeptvorschläge – Deutsch](docs/RECIPES.de.md)** · **[Recipes and personal drafts – English](docs/RECIPES.en.md)**

<p align="center">
  <a href="https://drevos-smoker-control.thankfulchick1.chatgpt.site"><img src="https://img.shields.io/badge/Web_App-Open-18BFF0?style=for-the-badge" alt="Open Drevos Web App"></a>
  <a href="https://github.com/eignerth2010-byte/drevos-app/releases/tag/v0.7.0-preview.1"><img src="https://img.shields.io/badge/Android-APK_download-3DDC84?style=for-the-badge&amp;logo=android&amp;logoColor=white" alt="Download Android preview"></a>
</p>

<p align="center">
  <a href="https://github.com/eignerth2010-byte/drevos-app/releases"><img src="https://img.shields.io/github/v/release/eignerth2010-byte/drevos-app?include_prereleases&amp;label=preview" alt="Latest preview release"></a>
  <a href="https://github.com/eignerth2010-byte/drevos-app/blob/main/docs/LICENSING.md"><img src="https://img.shields.io/badge/use-free-green" alt="Free to use"></a>
  <a href="https://github.com/eignerth2010-byte/drevos-app/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Free%20Use-blue" alt="Free Use license with commercial redistribution terms"></a>
  <a href="https://github.com/eignerth2010-byte/drevos-app/blob/main/docs/PROTOCOL.md"><img src="https://img.shields.io/badge/cloud-encrypted%20relay-8A2BE2" alt="Remote access through an encrypted relay"></a>
  <a href="https://github.com/eignerth2010-byte/drevos-app/discussions"><img src="https://img.shields.io/badge/community-GitHub-5865F2?logo=github&amp;logoColor=white" alt="Community: GitHub Discussions"></a>
</p>

**Lizenz ab 21.11.2026:** Private und betriebsinterne Nutzung kostenlos; Verkauf und kommerzielle Weitergabe nur mit vorheriger schriftlicher Freigabe von **Thomas Eigner**. [Bedingungen, frühere MIT-Fassungen und Kontakt](docs/LICENSING.md).

**License from 2026-11-21:** Free for private and internal business use; resale and commercial redistribution require **Thomas Eigner's prior written permission**. [Terms, earlier MIT versions and contact](docs/LICENSING.md).

**Already have HA or the app? [Was brauche ich zusätzlich?](docs/HA-UND-APP.de.md)** · **[HA + app, English](docs/HA-UND-APP.en.md)**

**[Einfach starten – Pi und App installieren](docs/INSTALLATION.de.md)** · **[Easy setup – Pi and app](docs/INSTALLATION.en.md)**

[Welcher Pi, welches Netzteil und welches Kabel? / Hardware list](docs/HARDWARE.md)

[Deutsch – vollständige Anleitung](README.de.md) · [English – complete guide](README.en.md)

Standalone **iOS, Android and installable web app** for a Drevos smoker connected to a Raspberry Pi. Home Assistant, a VPN and router port forwarding are not required. An optional existing Home Assistant integration can continue using the same local gateway.

The owner pairs their oven by scanning or pasting a private code from the Pi's temporary setup page. The same pairing works at home and away through an encrypted, live-only relay. Ordinary app users do not need a hosting account, their own server or a subscription. The service operator needs one hosting account; free-tier usage is limited.

Version **0.7.0 preview** adds voluntary remote maintenance and reading verification. Update the Pi gateway once to **0.2.0** for these new features; existing oven pairing is retained. Watches, car status displays, the shared recipe catalog and manual phase starts remain available. [Simple Pi guide](docs/MAINTENANCE.en.md) · [Watch and car setup](docs/WATCH-AND-CARPLAY.en.md). Native builds, emulator checks and outstanding hardware tests are recorded in [validation](docs/VALIDATION.md). Only the verified `drevos_fx3u_v1` PLC profile is supported.

Download the [Android, Wear OS and iPhone 0.7.0 preview](https://github.com/eignerth2010-byte/drevos-app/releases/tag/v0.7.0-preview.1). Use **`Drevos-Android-0.7.0-ARM.apk` on the phone**, **`Drevos-Wear-OS-0.7.0-ARM.apk` on the watch**, and **`Drevos-iPhone-0.7.0-UNSIGNED.ipa` including the Apple Watch app** for Apple signing. Update the existing Android phone app without uninstalling it. Package and template test signature are retained, versionCode 8. The iPhone, Watch and status extension require signing with your Apple team before installation. The web app is published separately. [Pairing and requirements](docs/WATCH-AND-CARPLAY.en.md) · [Updates](docs/UPDATES.md).

**[Open the installable Web App](https://drevos-smoker-control.thankfulchick1.chatgpt.site)** · [iPhone/Android installation and self-hosting guide](docs/WEB-APP.md). Open in Safari on iPhone, add to the Home Screen, then pair inside the installed app. No weekly Apple signing is required for the web app.

Included: native app, installable PWA and smoker-style interface, local Pi gateway, outbound encrypted Pi agent, Cloudflare relay source, short-lived QR/copy pairing page, installers, systemd units, tests, and German/English user and GitHub guides.

The temporary community wordmark and resale terms introduced in 0.3.1 remain unchanged. Private and internal business use remain free; earlier MIT versions retain their rights. [License details](docs/LICENSING.md).

## Connection

```mermaid
flowchart LR
  A[Phone app] <-->|Encrypted messages| R[Public relay]
  R <-->|Outbound connection| P[Raspberry Pi]
  P <-->|Local authenticated API| G[Drevos gateway]
  G <-->|Verified serial profile| O[Smoker PLC]
```

The relay cannot decrypt readings or control messages. Commands require a fresh one-use ticket from the Pi, are checked again by the local gateway, and are never retained for later delivery. Loss of connectivity disables the app's controls; the PLC continues its own program.

## Source and license

- [Web app / PWA](docs/WEB-APP.md)
- [Mobile app](mobile/README.md)
- [Relay deployment](cloud/README.md)
- [Protocol](docs/PROTOCOL.md) and [privacy](docs/PRIVACY.md)
- [GitHub publishing: DE](docs/GITHUB.de.md) / [EN](docs/GITHUB.en.md)
- [Free-use license](LICENSE); project artwork and brand names have [separate notes](mobile/BRAND-NOTICE.md).

Keep gateway configuration, cloud agent configuration and pairing codes private. Neither real credentials nor the original PLC project are part of this repository.

## Vorschau / Preview

![Rezeptsammlung 0.4.0 – Web-App / Recipe collection](docs/assets/drevos-recipes-web-demo.jpg)

40 Rezepte mit aufbereiteten Bildern, Quellenhinweisen und einzeln vorbereiteten Phasen. Gezeigt ist die Web-App im Demomodus. / 40 recipes with restored photos, source notes and separate phase preparation; Web App in demo mode.

![Drevos – Beispielansicht / Sample interface](docs/assets/drevos-app-demo.jpg)

Drevos-App 0.3.1 – Web-App im Demomodus mit Beispielwerten. / Drevos app 0.3.1 – Web App in demo mode with sample values.

## Mitwirkende / Contributors

**Thomas Eigner** – Ersteller / creator. **ChatGPT (OpenAI)** – KI-Unterstützung bei Entwicklung, Tests und Dokumentation / AI assistance with development, software checks and documentation. [Details](CONTRIBUTORS.md).

## Unterstützen / Support

Wenn dir dieses Projekt hilft, kannst du die Weiterentwicklung mit einer freiwilligen Spende über PayPal unterstützen. Vielen Dank!

If this project helps you, you can support its continued development with a voluntary donation via PayPal. Thank you!

[![PayPal – Spenden / Donate](https://img.shields.io/badge/Donate-PayPal-0070BA?logo=paypal&logoColor=white)](https://www.paypal.com/donate/?hosted_button_id=GSMP9644VUY8C)

QR-Code scannen / Scan the QR code:

[![PayPal – Spenden-QR-Code / Donation QR code](docs/assets/paypal-donate-qr.png)](https://www.paypal.com/donate/?hosted_button_id=GSMP9644VUY8C)
