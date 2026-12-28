# Stiebel Eltron DHE Connect for Home Assistant (Unofficial)

<img src="custom_components/stiebel_dhe_connect/brand/icon@2x.png" alt="Unofficial DHE Connect integration icon" width="96" height="96">

[![Validate](https://github.com/memphi2/ha-dhe-connect/actions/workflows/validate.yml/badge.svg)](https://github.com/memphi2/ha-dhe-connect/actions/workflows/validate.yml)
[![GitHub Release](https://img.shields.io/github/v/tag/memphi2/ha-dhe-connect?sort=semver&label=release)](https://github.com/memphi2/ha-dhe-connect/releases)
[![License MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Control your instantaneous water heater from Home Assistant and see water flow,
power and temperatures as they change. Home Assistant connects directly to the
DHE on your home network. This is an unofficial community integration.

**[User guide](docs/README.md)** | [Deutsche Anleitung](docs/de.md) | [Help](docs/troubleshooting.md)

[![Open your Home Assistant instance and open this repository in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=memphi2&repository=ha-dhe-connect&category=integration)

- Current version: `2.2.0`
- Minimum supported Home Assistant version: `2026.10.4`

## Installation

1. On Home Assistant 2026.11 or newer, use the Marketplace button above.
   On 2026.10.4 or newer in the 2026.10 series, install through HACS and restart.
2. Open **Settings > Devices & services > Add integration** and choose
   **Stiebel Eltron DHE Connect**.
3. Select your heater or enter its address and port (normally `8443`).
   Confirm pairing on the DHE display when asked.

The connection is local but **not encrypted**. Use a trusted network.
See [what Home Assistant stores](PRIVACY.md).

Already connected? Keep your existing entry. See [updates](docs/installation.md#updates)
or [switching from Climate to Water heater](docs/migration_policy.md).

## Your first dashboard

Start with **Water heater**, **Current water flow** and **Current power consumption**.
Turning the heater on enables heating. It does not mean water is running.
**Setting a temperature while the heater is off switches heating back on.**

<img src="assets/dhe-connect-card.png" alt="DHE Connect Card with heater controls and readings" width="420">

The [DHE Connect Card](https://github.com/memphi2/ha-dhe-connect-card) shown above
is optional. You can also use Home Assistant's built-in cards.

## Documentation

- [Installation and pairing](docs/installation.md) | [Supported devices](docs/firmware_matrix.md)
- [Controls and sensors](docs/entities.md) | [Everyday use](docs/use-cases.md)
- [Automation examples](docs/examples.md) | [Limits](docs/known_limitations.md)
- [Troubleshooting](docs/troubleshooting.md) | [Privacy](PRIVACY.md) | [Security](SECURITY.md)
- [License and artwork](docs/legal.md)

### Removal

Remove the device entry under **Settings > Devices & services** before uninstalling.
Check [what happens to your dashboards and pairing](docs/installation.md#removal) first.
