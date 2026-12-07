# Remote maintenance and installation verification

[Deutsch](MAINTENANCE.de.md) · [Hardware](HARDWARE.md) · [Installation](INSTALLATION.en.md)

App/Web App **0.7.0** and Pi gateway **0.2.0** add optional remote maintenance. Access starts **disabled**. A separate service accepts protected local owner requests; it opens the external maintenance connection only after an explicit grant. Normal oven pairing is retained.

## Update an existing Pi once

Run these commands **in the Raspberry Pi terminal after connecting by SSH**, not in a Home Assistant OS terminal. Keep the existing SD card and installation.

Older installations do not have the new short update command. Bootstrap it once:

```sh
curl -fsSL https://raw.githubusercontent.com/eignerth2010-byte/drevos-app/main/scripts/setup-pi.py -o /tmp/drevos-setup.py
sudo python3 /tmp/drevos-setup.py
```

For subsequent Pi updates:

```sh
sudo drevos-update
```

The helper downloads the official small Pi release, verifies its SHA-256 digest and prepares a fresh program environment. Existing credentials, pairing, temperature addresses and oven write permission remain unchanged. The gateway and any existing app agent restart briefly. An active maintenance session defers its own service replacement until the session ends. No PLC setpoints or outputs are written.

**Already using HA:** reuse the same Pi; never run two serial readers. Add app pairing with `sudo drevos-update --cloud` and follow [HA + app](HA-UND-APP.en.md). Local HA and the local verification tool do not need a relay connection.

**Already using the app:** update the Pi once, then install the new phone app over the existing installation. Do not uninstall first. Reopen the Web App online to load its new version. The native iPhone app and Web App are separate installations; native iPhone packages require Apple signing.

## Enable and end a session

1. In the paired app open **Device → Remote maintenance**.
2. Read the full-access description and choose **Allow full access for 15 minutes**.
3. Wait for **Ready**, copy the private `DVS1-` code and share it only with your chosen supporter. It is separate from the normal oven pairing code.
4. The supporter opens **Info → Connect as supporter** in their app and enters the code. Their app does not need your normal oven pairing.
5. You can see the remaining time and connected supporter. **End maintenance now** revokes access; it also ends automatically on expiry.

The grant allows **full system read and write access** to Pi files, settings, software and services as root, without a new owner prompt for every repair. Ending/expiry aborts running maintenance commands, but completed changes remain. Access is not restored after restarting the service. A person with system privileges can make persistent system changes, so share the code only with someone you intend to trust with that access.

Local Pi commands:

```sh
sudo drevos-maintenance start
sudo drevos-maintenance status
sudo drevos-maintenance stop
```

`start` displays the private code locally. `status` hides it unless `--show-code` is added. Do not publish codes in issues or screenshots. No registration, VPN or router port forwarding is needed. Users pay no fee; the existing free operator plan's usage limits also apply to maintenance.

## Compare the supported readings

Use **Device → Compare readings with the display → Read values now**, or:

```sh
sudo drevos-maintenance verify
```

The tool reads 15 supported values: actual and target temperatures, smoke setting, timer values and supported operating states. Mark each **Correct**, **Different** or **Not checkable**. Enter the actual display value for a difference. The report stays private in `/var/lib/drevos-maintenance/verification.json`. Comparison never enables oven write permission.

## Find the actual temperature in D300–D319

1. Leave the oven idle in manual mode: heating, smoke and timer off.
2. Choose **Core** or **Chamber** under **Find temperature address**.
3. Enter the real oven display temperature, e.g. `52.5` or `-2.2`, and compare.
4. Change the selected probe's temperature and compare fresh display values. Warm the core probe by hand, then let it cool; do not start heating just for this test.
5. At least three distinct temperatures spanning 0.5 °C are required. Each comparison reads fresh signed words **D300 through D319**, scaled by ten.
6. Only a unique matching register history is adopted as a read address. Missing or ambiguous matches leave the configuration unchanged. Compare the resulting temperature with the display again.

If the two channels are swapped, confirm the other probe independently within the same verification session; both confirmed assignments can be adopted together. A search lasts at most ten minutes with eight comparisons. Start a new search afterwards.

Local core probe search:

```sh
sudo drevos-maintenance search core
```

Use `chamber` for the chamber probe. Adoption saves `temperature_registers` in `/etc/drevos/gateway.json` and reloads the read mapping. It does not write PLC registers or start the oven. D311/D312 remain the defaults until another mapping is confirmed. Correct read values do not verify unknown write addresses on another controller.

## Troubleshooting

| Situation | Action |
| --- | --- |
| `drevos-update: command not found` | Run the two bootstrap commands above first. |
| Pi update required | Update the Pi, then reconnect. Check Pi/network connectivity if the connection itself is unavailable. |
| Maintenance connection not ready | Check Pi internet access and the configured relay. End and start a fresh grant if needed. Do not forward router ports. |
| Expired or already claimed code | Owner ends the old grant and creates a new one. Codes are not extended. |
| Command not confirmed | Read status; never blindly repeat a write that might already have executed. |
| No unique temperature match | Check the actual display value, Celsius unit and probe variation. Do not guess addresses outside the supported range. |
| No oven readings | Check cable, oven power and gateway. Only one service may own the serial port. |

PC supporters can also use `drevos-maintenance connect` from the Python package. It prompts for the private code without echo. Non-interactive repairs use private `--code-file` and `--command-file` inputs. Writes are sent once, with no automatic retry after uncertain network results.

The updater stops if heating, smoke, timer or automatic mode is reported active. Run it again after the process ends.
