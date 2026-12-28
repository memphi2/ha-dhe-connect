# Install Stiebel Eltron DHE Connect

[User guide](README.md) | [Deutsch](de.md) | [Help](troubleshooting.md)

## Requirements

- Home Assistant **2026.10.4** or newer.
- A [compatible heater](firmware_matrix.md) with its local web interface reachable
  from Home Assistant. No public internet access to the heater is needed.
- Access to the heater display to confirm pairing.

The heater connection is unencrypted, including on port 8443. Use a trusted
network and keep request logs private. [Privacy](../PRIVACY.md)

## Install

**Home Assistant 2026.11 or newer:** [Open Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=memphi2&repository=ha-dhe-connect&category=integration),
select **Stiebel Eltron DHE Connect** and install. Follow any restart prompt.

**Home Assistant 2026.10.4 or later in the 2026.10 series:** Find the same name in
HACS, download the integration and restart Home Assistant.

## Connect your heater

1. Go to **Settings > Devices & services**. If your DHE appears under discovered
   devices, choose **Configure**. Otherwise choose **Add integration > Stiebel Eltron DHE Connect**.
2. Select your heater, scan the local network or enter its host and port.
   Enter just the IP address or hostname, without a URL or port. Put the port
   in its own field. The default is **8443**.
3. Give the heater a name you will recognize. Match **Internal scald protection**
   to the installed Tmax setting. This option only limits Home Assistant controls;
   it does not change the physical setting.
4. Confirm the request on the heater display when prompted. Wait for setup to
   complete, then [check the readings](README.md#connect-and-check-the-readings).

## Existing Installations

Keep your existing entry and installation method. Do not install a second copy
or pair again just because the name changed. Use **Reconfigure** on the entry
for a new address, port, name or temperature limit.

## Updates

1. Back up Home Assistant and read the release notes.
2. Install the offered update under **Settings > Updates** or in HACS if it
   manages your installation. Complete the restart.
3. Check that the device connects. When upgrading from v2.0.10 or earlier,
   [replace old climate references](migration_policy.md).

If an update is missing, check your Home Assistant version and allow time for
the catalog to refresh. Reinstalling does not make an update appear sooner.

## Manual installation

Use this only if neither catalog manages the integration. From the chosen
[release](https://github.com/memphi2/ha-dhe-connect/releases), put the integration
files in `/config/custom_components/stiebel_dhe_connect/`. The folder must contain
`manifest.json`, `brand/` and `translations/` directly. Back up and replace the
complete folder on updates. Restart Home Assistant. Keep the existing entry.

## Removal

1. Check dashboards and automations that use this heater. Removing its entry
   also removes its entities.
2. Under **Settings > Devices & services**, open the integration and delete only
   the heater entry you no longer want.
3. If no heaters remain, uninstall through Marketplace or HACS. For a manual
   installation, remove only the integration folder above. Restart as requested.

Removing the entry does not revoke access on the heater. If a pairing credential
was exposed, [revoke it on the device](../SECURITY.md#token-handling).
