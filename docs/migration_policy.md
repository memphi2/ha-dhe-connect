# Update an existing dashboard

[User guide](README.md) | [Updates](installation.md#updates)

## Moving From Climate To Water Heater

After updating from v2.0.10, keep your existing device and pairing. Find the new
`water_heater.*` entity on its device page. Replace references to the old
`climate.*` setpoint in dashboards, scripts, scenes, templates and automations;
use a card that supports water heaters. Custom names and entity-specific
settings may need to be reapplied. There is no second active thermostat.

Use `water_heater.set_temperature` with the same `temperature` value. Replace
`climate.set_hvac_mode` calls for `heat` and `off` with `water_heater.turn_on`
and `water_heater.turn_off`, respectively. Compare the enabled state to
`electric`, not `heat`: it means heating is enabled, not that water is flowing.
Setting a temperature while off still enables heating, as on the device.
Keep old history if required; it is not rewritten into the new domain.
An unavailable old climate registry entry can be removed manually after
checking references. No registry entries are deleted automatically.
