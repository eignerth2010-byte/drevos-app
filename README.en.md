# Drevos app – English guide

**Extended temperature mode:** Standard stays at 120 °C. Up to 150 °C only for suitably equipped Smart 20/30/50 ovens meeting the manufacturer conditions with a heat-resistant replacement door seal. [Requirements and confirmations](docs/EXTENDED-TEMPERATURE.en.md).

**Remote maintenance and D300–D319 verification (0.7.0 / Pi 0.2.0):** [Simple setup and update guide](docs/MAINTENANCE.en.md). Owner-activated temporary full access, no extra account or VPN.


**Watches, Android Auto & CarPlay (0.6.0 preview):** [Compatibility, pairing and controls](docs/WATCH-AND-CARPLAY.en.md).

**New recipes without another application update:** [Shared catalog guide](docs/ONLINE-RECIPES.en.md). Install app 0.5.0 / HA 0.3.0 once.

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

**New in 0.5.0:** Load new recipes centrally without updating the app or HA each time. Saved text and settings remain readable offline. [Guide](docs/ONLINE-RECIPES.en.md).

**License from 2026-11-21:** Free for private and internal business use; resale and commercial redistribution require **Thomas Eigner's prior written permission**. [Terms, earlier MIT versions and contact](docs/LICENSING.md).

**Already use Drevos in Home Assistant? [Add only the app](docs/HA-UND-APP.en.md#a-home-assistant-works-add-the-app).** Or [add HA to an existing app setup](docs/HA-UND-APP.en.md#b-the-app-works-add-home-assistant).

**New here? [Easy setup – install the Pi and app](docs/INSTALLATION.en.md).** Includes the hardware list, copyable commands and web/native app setup.

**[Pi models, supplies and exact cable](docs/HARDWARE.md)**. The shared service URL is preconfigured; normal users do not replace a relay/account placeholder.

This is a **standalone Android, iPhone/iPad and installable web app**. Home Assistant, VPN software and router port forwarding are not required. The Raspberry Pi makes an outbound connection to a shared relay service. An existing HA installation can continue independently.

App users can use the app and service free of charge. **The project operator** sets up the shared service once; ordinary users do not need a hosting account, server or subscription. Free hosting plans have capacity limits. Unlimited permanently free operation is not guaranteed.

Version **0.7.0 preview** adds voluntary remote maintenance and reading verification. Update the Pi gateway once to **0.2.0** for these new features; existing oven pairing is retained. Watches, car status displays, the shared recipe catalog and manual phase starts remain available. [Simple Pi guide](docs/MAINTENANCE.en.md) · [Watch and car setup](docs/WATCH-AND-CARPLAY.en.md). Native builds, emulator checks and outstanding hardware tests are recorded in [validation](docs/VALIDATION.md). Only the verified `drevos_fx3u_v1` PLC profile is supported.

## Install the Web App

**[Open Drevos Web App](https://drevos-smoker-control.thankfulchick1.chatgpt.site)**. On iPhone open in Safari, choose **Share → Add to Home Screen**, then pair inside the installed app. On Android choose **Install app** in the browser menu. No Apple Developer subscription or weekly signing is required. [Full PWA guide](docs/WEB-APP.md).

## Download the app

Download the [Android, Wear OS and iPhone 0.7.0 preview](https://github.com/eignerth2010-byte/drevos-app/releases/tag/v0.7.0-preview.1). Use **`Drevos-Android-0.7.0-ARM.apk` on the phone**, **`Drevos-Wear-OS-0.7.0-ARM.apk` on the watch**, and **`Drevos-iPhone-0.7.0-UNSIGNED.ipa` including the Apple Watch app** for Apple signing. Update the existing Android phone app without uninstalling it. Package and template test signature are retained, versionCode 8. The iPhone, Watch and status extension require signing with your Apple team before installation. The web app is published separately. [Pairing and requirements](docs/WATCH-AND-CARPLAY.en.md) · [Updates](docs/UPDATES.md).

## Requirements

- A smoker matching the verified **`drevos_fx3u_v1` PLC profile**. A Drevos badge alone does not establish compatibility. Other programs/controllers require register validation before enabling writes.
- Raspberry Pi 3 B, 3 B+, 4 B or Zero 2 W, Raspberry Pi OS, Python 3.11+, power supply, microSD and internet. All use the same program; 64-bit OS is recommended. Zero 2 W requires a USB OTG adapter for the cable. Only the 3 B+ has been physically verified.
- An electrically compatible PLC programming cable. A USB-chip name alone is insufficient; never connect GPIO directly to an RS-232 interface.
- A current browser with HTTPS, IndexedDB and Web Crypto for the web app. Alternatively, the native app: Android 7+ or iOS/iPadOS 16.4+. Android preview APKs include ARM64 and ARMv7.
- The operator-provided relay endpoint, automatically included in the Pi package and private pairing code.

## End-user setup

1. Install the verified Pi software and connect the Pi to the oven and home network.
2. Open the temporary Pi page, normally `http://drevos-pi.local:8765`.
3. In the app choose **Pair oven** and scan its QR code.
4. On the same phone, use **Copy code** on the Pi page, then **Paste code** in the app.
5. Press **Connect oven**, compare readings with the oven display, then close the setup page with **Done**.

The Pi generates the private code automatically. Keep it private: it grants access to this oven. The page is only opened on the home LAN for five minutes. Pair once at home; the saved pairing then works when away. Both Pi and phone need internet, with no HA involvement.

## Pi installation from source

Install Raspberry Pi OS with Python 3.11+ and copy this repository to the Pi. Run:

```sh
sudo sh scripts/install-gateway.sh
```

The installer creates private `/etc/drevos/gateway.json` without starting serial access. It proposes an adapter only when exactly one `/dev/serial/by-id/` device exists. Review the actual adapter, verified profile and bind address locally. New installations default to read-only control. Never publish its token.

Stop any competing serial-port service, then:

```sh
sudo systemctl enable --now drevos-gateway.service drevos-native-poweroff.path
```

Verify readings and the controller profile against the display. Enable `allow_control` deliberately only for the verified profile, then restart the gateway. The app can display readings while controls remain disabled.

**Normal installation:** The shared service is already configured in `cloud/endpoint.json`. Run exactly this command in the Pi project folder; do not append a server URL or replace an account placeholder:

```sh
sudo sh scripts/install-cloud.sh
```

The included shared service is `https://drevos-relay.eigner-th2010.workers.dev`. App users do not need a Cloudflare account. Running your own relay is a separate developer route in [cloud/README](cloud/README.md).

The installer adds the separate `drevos-cloud.service`, with private keys under `/etc/drevos-cloud/`. It upgrades older gateway software to the version that immediately refuses busy writes, preserving existing configuration and PLC values. A gateway upgrade briefly restarts its API.

Open the five-minute LAN pairing page using the hostname from the easy setup guide:

```sh
sudo /usr/local/bin/drevos-cloud --pair --pair-bind drevos-pi.local
```

Visit `http://drevos-pi.local:8765` on the home network. If the hostname differs, use it in `--pair-bind` and the browser URL and also specify it with `--pair-hostname`. Never forward this setup page or the local gateway port to the internet.

Check startup:

```sh
systemctl is-active drevos-gateway.service drevos-cloud.service
```

Updates reuse the same scripts and preserve existing pairing keys. Back up private configuration before deliberately rotating keys. Removing pairing in the app only forgets this phone; it does not revoke other paired phones.

## Controls

**Oven:** view chamber/core temperatures and smoke level. Edit targets and press **Apply**. Limits: chamber 0–120 °C, core 0–115 °C, smoke 0–100%. A positive target does not start heating or smoke. Separate heating/smoke starts ask for confirmation; smoke also triggers the PLC's automatic ignition. Zero disables the relevant request; a zero core target disables that completion criterion.

**Timer:** set 1–9999 minutes, start, pause and reset. Elapsed/remaining time comes from the PLC, not a phone clock. Starting the timer does not start heating or smoke. Pause/reset/shutdown require heating and smoke off; reset/shutdown also require a paused timer.

**Connection:** change language, refresh, remove this phone's pairing or shut down the Pi. The app cannot power the Pi back on. Pi shutdown does not disconnect oven mains power.

Loss of connectivity makes readings unavailable and disables controls. Unconfirmed writes are never retried automatically; inspect actual oven state after an error. The PLC continues independently. This app is not an emergency stop. Automatic mode and unsupported temperature units lock manual controls.

The **demo** is isolated synthetic data. The web app also supports real pairing and remote access. It encrypts pairing in origin-local browser storage; native apps use the operating system's protected storage. See the [PWA guide](docs/WEB-APP.md).

## Installing Android/iPhone builds

See [mobile/README](mobile/README.md). Android preview APKs can be installed as files. Use a persistent private signing key for maintained public updates.

An unsigned iPhone IPA cannot be installed directly. Private testing needs personal Apple signing; [Sideloadly](https://sideloadly.io/) is one possible Windows route, with free signing renewed every seven days according to its provider. Enter Apple credentials yourself only in the relevant sign-in window. Convenient App Store distribution needs separate developer registration, signing and review. The app can still be free for end users.

macOS 13 Ventura cannot run the Xcode 26.4+ required for this Expo SDK 58 project. GitHub builds use a hosted current Mac; app users do not need a Mac.

## Service operator

Only the project operator provisions the relay once: [cloud/README](cloud/README.md). Cloudflare's free plan has hard usage limits and does not automatically become a paid subscription; exceeding limits can interrupt connectivity. Plan capacity and maintenance before serving many users. [Official limits](https://developers.cloudflare.com/durable-objects/platform/pricing/).

[Privacy](docs/PRIVACY.md) · [Validation](docs/VALIDATION.md) · [GitHub guide](docs/GITHUB.en.md) · [Deutsch](README.de.md)

## Preview

![Drevos sample interface](docs/assets/drevos-app-demo.jpg)

Drevos app 0.3.1 – Web App in demo mode with sample values.

## Contributors

Created by **Thomas Eigner**, with AI assistance from **ChatGPT (OpenAI)** for development, software checks and documentation. [Contributor acknowledgements](CONTRIBUTORS.md).

## Support this project

If this project helps you, you can support its continued development with a voluntary donation via PayPal. Thank you!

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-0070BA?logo=paypal&logoColor=white)](https://www.paypal.com/donate/?hosted_button_id=GSMP9644VUY8C)

Or scan the QR code:

[![PayPal donation QR code](docs/assets/paypal-donate-qr.png)](https://www.paypal.com/donate/?hosted_button_id=GSMP9644VUY8C)
