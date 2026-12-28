# Troubleshooting

[User guide](README.md) | [Installation](installation.md) | [Controls](entities.md)

## Where to start

| What you see | Check first |
|---|---|
| Nothing is discovered | [Add by address](#heater-not-found) |
| The heater is offline or keeps reconnecting | [Check connectivity](#offline-or-reconnecting) |
| Home Assistant asks to pair again | [Check the repair message](#pairing-required--token-invalid--repairs) |
| A temperature is capped or heating starts unexpectedly | [Temperature limits](#temperature-and-memories) |
| A reading is missing, unknown or unavailable | [Check the device page](#missing-readings) |
| Too many history entries | [Reduce history](#recorder-and-history) |
| The issue persists | [What to include in a report](#get-help) |

## Heater not found

Open the heater's local web interface. If it opens, note the hostname or IP
address and port. Add **Stiebel Eltron DHE Connect** manually. Enter the host
without `https://`, a path or a port. Use the separate port field (usually 8443).

Automatic discovery needs local multicast traffic. A phone on a different Wi-Fi
network may see the heater even when Home Assistant cannot. The network scan
only covers a limited private IPv4 range. Try the known address instead.

If the heater is already listed, choose **Reconfigure** on that entry.
For two similar heaters, compare their device details locally before changing
an address. Do not add the same unit twice.

## Offline or reconnecting

1. Check **Connection state** and **Last reconnect reason** on the device.
2. Check that the heater is reachable from the network Home Assistant uses.
   If the web interface is also unavailable, resolve the network problem first.
3. If its address has changed, choose **Reconfigure** and correct the host or port.
4. After a restart, allow time for reconnection. If the heater is reachable but
   the entry has not recovered, reload the entry once. If readings resume and
   no pairing repair remains, keep the existing pairing.

A saved target temperature can remain visible during a brief outage. Use
**Connection state** to check whether the device is online.

## Pairing required / token invalid / Repairs

If Home Assistant reports **DHE pairing needs repair** or **DHE token is invalid**,
check that the address belongs to the correct heater. Open **Settings > System >
Repairs**, follow the prompt and confirm on the DHE display. The entry reloads
after successful pairing.

Only if the credential needs replacing and no repair is offered, enable
**Repair pairing** in the device's entity list and press it once. It clears the
saved credential and starts pairing again. Stay near the display. Do not delete
the integration entry or edit Home Assistant storage.

## Missing readings

- **Missing:** Check disabled entities on the heater's device page. Enable the
  specific timer, counter or diagnostic you want.
- **Unknown:** The heater has not supplied a value yet. Check again after normal
  hot-water use. An empty memory slot needs a saved preset.
- **Unavailable:** Check whether other readings are also offline. After updating
  from an older version, [replace the old climate control](migration_policy.md).
- **Radio or weather:** Check the same function on the DHE. Add a favorite in
  **Configure**, then select it under **Radio** or **Weather location**.

## Temperature and memories

Check **Child safety** and the internal scald-protection setting under
**Reconfigure**. The lower limit applies. Setting a temperature while heating
is off turns it back on. Check automations that send a temperature after an
off command.

For preset automations, target the matching slot: `number.set_value` changes the
temperature, `text.set_value` renames it and `button.press` recalls it. Enable
optional slots 3 to 12 before use.

## Recorder and history

Check which entity changes most often in **History**. A running timer can
change every second. If you only need the timer switch, leave the remaining-time
sensor disabled. Keep cumulative water and energy sensors if you want long-term
totals. Disable optional diagnostics that you do not use.

## Get help

1. Record your Home Assistant and integration versions, heater model, firmware
   if visible, local time of the problem and the exact message.
2. In **Settings > Devices & services**, open the integration menu and choose
   **Enable debug logging**. Reproduce the issue once. Disable logging to
   download the log and download diagnostics for the affected entry.
3. Review both files. Remove personal data, network addresses, identifiers,
   pairing codes and credentials. Never post backups or raw browser captures.
4. [Open an issue](https://github.com/memphi2/ha-dhe-connect/issues/new/choose)
   with the steps, expected result, actual result and sanitized evidence.
   For a security issue, [report privately](../SECURITY.md#reporting-vulnerabilities).
