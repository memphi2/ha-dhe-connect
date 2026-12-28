# Use your DHE Connect in Home Assistant

[Deutsch](de.md) | [Installation](installation.md) | [Controls](entities.md) | [Help](troubleshooting.md)

## Before you start

Check [your model](firmware_matrix.md) and open its local web interface from
your home network. Have the DHE display within reach. If the heater is already
in Home Assistant, go straight to [updates](installation.md#updates).

## Connect and check the readings

1. [Install the integration and confirm pairing](installation.md). For multiple
   heaters, add one at a time and name each after its room.
2. Open **Settings > Devices & services > Stiebel Eltron DHE Connect**.
   Select the device and look for the **Water heater** control.
3. Open a hot tap briefly and watch **Current water flow** and **Current power
   consumption**. Flow tells you whether water is running. Power tells you
   whether the heater is using electricity. Close the tap and check the readings.
4. Add those three entities to your dashboard. For a history of consumption,
   use the energy and volume counters instead of the live readings.

## What would you like to do?

| Task | Where to start |
|---|---|
| Set a temperature or recall a preset | [Water heater and memories](entities.md#water-heater) |
| Use Eco, bath fill or a timer | [Everyday controls](entities.md#everyday-controls) |
| Change a station or weather location | [Radio and weather](entities.md#radio-and-weather) |
| Track water, electricity and costs | [Consumption](entities.md#consumption) |
| Build an automation | [Examples](examples.md) and [ideas](use-cases.md) |
| Move from the old climate control | [Update your dashboard](migration_policy.md) |
| Resolve missing readings or a pairing prompt | [Troubleshooting](troubleshooting.md) |
| Remove a heater | [Removal](installation.md#removal) |

Keep the DHE interface on your private network. See [privacy](../PRIVACY.md) and [security](../SECURITY.md)
before sharing logs. [Compatibility limits](known_limitations.md) and [legal information](legal.md).
