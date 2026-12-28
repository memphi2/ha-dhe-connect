# What to expect from your heater

[User guide](README.md) | [Supported models](firmware_matrix.md)

- Home Assistant connects locally. If the heater is offline, a saved target
  temperature can still be visible. Check **Connection state** before relying on it.
- Automatic discovery can miss devices on a different Wi-Fi network or subnet.
  [Enter the address manually](installation.md#connect-your-heater) instead.
- Features depend on the heater and firmware. A radio station or forecast that
  does not work on the DHE itself cannot be restored by Home Assistant.
- Some counters stay unknown until there has been a draw of hot water.
  A timer countdown can be interrupted by a restart or lost connection.
- This is a community integration, not manufacturer support.
  [Get help](troubleshooting.md#get-help) with your specific setup.
