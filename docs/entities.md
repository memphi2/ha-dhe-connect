# Controls and readings

[User guide](README.md) | [Automation examples](examples.md) | [Troubleshooting](troubleshooting.md)

Open **Settings > Devices & services > Stiebel Eltron DHE Connect** and select
your heater. If a control is missing, open the device's entity list and include
disabled entities. Enable only the ones you need. Names depend on your language
and the name you gave the heater.

## Water heater

Use **Water heater** to turn heating on or off and change the target in steps
of 0.5 °C. **Changing the target while off turns heating on.** For automations,
the state `electric` means heating is enabled. Use **Current water flow** to tell
whether someone is drawing water.

| Reading | What it tells you |
|---|---|
| Target temperature | What the heater is set to deliver |
| Inlet / outlet temperature | What the heater measures before and after heating |
| Current water flow | Litres per minute passing through the heater |
| Current power consumption | Electrical power in kW right now |
| Device status | Whether the heater reports activity or a fault |

### Temperature limits and presets

**Reconfigure** lets you match the internal scald protection setting to the
physical Tmax setting. It does not change the heater's hardware. With **Child
safety** on, the lower of that setting and **Child safety temperature limit**
applies. The limit starts at 20 °C and changes in steps of 0.5 °C.

**Bridge maximum temperature (5 min)** requests a temporary override on the
heater. It is not a permanent temperature setting.

For a preset, edit its temperature and name, then press the matching
**Temperature memory** button to recall it. Memories 1 and 2 are always present
and cannot be deleted. Enable slots 3 to 12 individually. An unused slot may
show `unknown` until you save it. A delete button removes the corresponding
optional preset on the heater.

## Everyday controls

| Goal | What to use |
|---|---|
| Limit water flow | Set **Eco flow limit** to 4–15 L/min, then turn on **Eco mode**. |
| Track a bath fill | Set **Bath fill target volume** to 5–200 L. Use **Bath fill** to start or stop the function. Enable **Current bath fill volume** and **Bath fill remaining** to see progress. |
| Run a shower or brush timer | Set the duration (1–20 minutes), check the displayed unit and switch the timer on. Enable the remaining-time sensor for a countdown. |
| Reset a timer | Enable the matching reset button. It switches the timer off and restores the configured duration. |
| Run a wellness program | Choose Cold prevention, Winter pick-me-up, Summer fitness or Circulation boost. Turn the active switch off to stop. Some programs include a cold phase. |
| Rename the heater itself | Edit **DHE device name** under Configuration (up to 30 characters). Renaming a dashboard card does not rename the heater. |

## Consumption

**Total energy consumption** (kWh) and **Total water consumption** (m³) are
cumulative readings. Use them for long-term totals. Do not add a second counter
for the same consumption. Weekly and yearly readings are optional.

- **Last usage** shows the last draw's water, energy, duration and cost when available.
- **Saving monitor** distinguishes possible savings from actual savings. It also
  shows consumption and the share of time the feature was active.
- Under **Configuration**, set **Electricity price**, **Water price** and the
  **CO₂** factor using the units shown. These values are written to the heater.
- Optional **Hot water volume**, **Heating energy**, **Possible energy saving**
  and **Actual water saving** may stay unknown until the next use.

## Radio and weather

Select a favorite as the radio source. Previous and next move between favorites.
Open **Configure** on the integration to search by station name, genre or
location, add a favorite or remove one. **Disconnect radio pairing** affects
the radio, not the Home Assistant connection.

In **Configure**, search for a weather location by country and city. Add it to
favorites, then select **Weather location** to make it active. Adding a favorite
alone does not switch the forecast. The weather entity shows the active location
and its forecast.

For automations, use the actions under **Stiebel Eltron DHE Connect**.
Select the correct entry if you have more than one heater.

| Action | Result |
|---|---|
| `search_weather_location` | Find matching places and inspect the weather entity's `forecast_results`. |
| `add_weather_favorite` / `remove_weather_favorite` | Set a known favorite state without reversing it on repeated calls. |
| `toggle_weather_favorite` | Reverse the favorite status. |
| `select_weather_location` | Change the active forecast using a location ID or a search result. |

## Connection and diagnostics

Start with **Connection state** and **Error status**. **Reconnects** counts
successful reconnections, not failed attempts. **Last reconnect reason** and
**Next reconnect delay** help distinguish a temporary outage from repeated
failures. [Check the connection](troubleshooting.md) before using **Repair pairing**.

Device information, operating duration, nominal power, protection status and
network identifiers are optional. Keep product IDs and network identifiers private.
