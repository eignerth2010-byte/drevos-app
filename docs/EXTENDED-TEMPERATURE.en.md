# Extended temperature mode up to 150 °C

## Eligible ovens

Standard mode remains **0–120 °C**. Its dashboard, core target (0–115 °C), smoke,
timer and existing confirmations keep their previous behavior.

Extended mode is intended only for **Drevos Smart 20, Smart 30 and Smart 50**
ovens that meet the manufacturer's requirements for 150 °C. An appropriate
**heat-resistant replacement door seal** must already be fitted before enabling
the mode. An arbitrary replacement seal is insufficient. Follow the requirements
and any manufacturer software updates applicable to the actual oven. Selecting
a model does not make an otherwise incompatible PLC profile compatible.

Software cannot physically verify the seal or oven suitability. The operator's
acknowledgement must refer to the actual equipped oven. This mode does not change
the PLC program or its protective functions and does not replace a required
manufacturer retrofit.

**Use at your own risk. To the extent permitted by law, no liability is accepted
for damage resulting from this extension. Mandatory statutory rights remain
unaffected. Confirmation dialogs are not an overtemperature protection device.**

## Installation and activation

1. Update the Pi package to a version supporting extended mode first, then update
   the phone/Web app or HA integration. Required versions: gateway **0.3.0**,
   app **0.8.0**, or HA **0.5.0**. An app update alone cannot raise an older
   Pi gateway's limit.
2. Connect in manual Celsius mode. Heating must be off for every mode change.
3. Open the connected oven's settings in the app, or its Drevos controls in HA.
   Changing modes in HA requires an administrator.
4. Select extended mode, choose the Smart model and acknowledge the already met
   manufacturer conditions, including the replacement seal. Confirm the mode
   change **once**.
5. Only after the Pi confirms activation does the existing chamber field allow
   up to **150 °C**. A visible indicator identifies active extended mode.

Activation neither transfers a target nor starts heating. Mode belongs to the
connected Pi/oven rather than one phone. Other clients must read its fresh state.

## Controls and confirmations

| Action | Standard mode | Extended mode |
| --- | --- | --- |
| Change mode | One confirmation for the change | One confirmation for the change |
| Set chamber target | Existing behavior | Two separate confirmations |
| Start heating | Existing behavior | Two separate confirmations |
| Turn heating off | Existing behavior | No additional confirmation required |

In extended mode the two confirmations also apply to chamber values at or below
120 °C. Core, smoke and timer controls do not gain additional prompts. Recipe
phases still transfer settings only: they neither start heating/smoke nor advance
automatically to another phase.

An already enabled heater can react immediately to a changed target; both
dialogs explicitly warn about this.

The Pi requires short-lived, single-use authorizations for protected commands.
Cancellation, connection errors, changed operating conditions or expiry never
trigger an automatic retry. Read the actual state before operating again.

## Returning to standard mode

Turn heating off and set the chamber target to at most 120 °C. Then select
standard mode and confirm the change once. A higher target is not silently
clamped or cleared.

Restarting the Pi gateway service restores standard mode. **It does not stop
the independently running PLC or reset its target.** Existing values are still
read; standard mode rejects a new heating start with a target above 120 °C.

## HA, older clients, watches and car displays

- Existing compatible clients retain their normal standard-mode behavior.
- In HA, mode changes and protected chamber/heating-start operations require
  an active administrator.
- Extended-mode chamber writes and heating starts require the new Drevos
  controls and both confirmations. Direct HA entity services or older clients
  cannot substitute for these authorizations.
- Watches without the new confirmation flow cannot execute protected commands
  in extended mode. Use the current phone/Web app or HA Drevos controls instead.
  Turning heating off remains available.
- Android Auto and the CarPlay status display remain read-only.

This feature is neither manufacturer firmware nor evidence of a physical heating
test. Setpoint acceptance alone does not establish a suitable seal, temperature
regulation or thermal protection.
