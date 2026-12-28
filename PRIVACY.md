# Your data in DHE Connect

## What leaves your home?

The integration connects directly to the heater. It does not send telemetry,
credentials or usage data to the project maintainers. It does not fetch station
logos. The heater's own radio and weather services may use the internet.
Home Assistant updates, backups and any sharing you set up are separate.

**The connection to the heater is not encrypted.** HTTP and WebSocket requests
can include the pairing credential in the URL, even on port 8443. Use a trusted
local network, do not forward this port and keep network logs private.

## What stays in Home Assistant?

- **Setup:** Home Assistant stores your chosen name, address, settings and
  pairing credential. Discovery can cache local network names and addresses.
  The heater's identifiers help recognize it after an address change.
- **Daily use:** Temperatures, water use, power, costs, presets, radio favorites
  and the selected weather location can reveal household habits. Anyone with
  access to those entities may be able to see them.
- **History:** Recorder may save entity states and attributes. The optional
  Device info sensor omits unique identifiers and service contacts. Enabling
  a dedicated Product ID, WLAN MAC or Bluetooth MAC sensor exposes its value
  as a state and may add it to history. Leave these off unless needed.
- **Backups:** A backup can include credentials, identifiers and history.
  Store it securely. Updating the integration does not erase older records.

## Control and removal

Disable entities you do not need. Use Home Assistant's Recorder settings to
control history retention. [Remove the entry](docs/installation.md#removal)
when you stop using the heater. This does not erase backups, purge old history
or revoke authorizations on the device. If a credential was disclosed,
[revoke it on the heater](SECURITY.md#token-handling).

## Getting help

Sharing diagnostics is optional. Review logs and diagnostics before posting.
Remove names, addresses, identifiers and credentials. Do not share browser
captures, pairing requests, raw storage or backups. Public GitHub issues can
be read by anyone. [Report security issues privately](SECURITY.md#reporting-vulnerabilities).
