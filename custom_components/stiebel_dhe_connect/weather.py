"""Weather platform for DHE Connect."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast

from homeassistant.components.weather import WeatherEntity
from homeassistant.components.weather.const import WeatherEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import weather_mapping as weather_model
from .async_helpers import create_background_task
from .client import DHEClient
from .entity_helpers import StiebelDHEEntityMixin
from .entity_state_helpers import connected_and_ready
from .runtime_helpers import get_runtime_data

if TYPE_CHECKING:
    from homeassistant.components.weather import Forecast

PARALLEL_UPDATES = 0
_LOGGER = logging.getLogger(__name__)
ForecastType = Literal["daily", "hourly", "twice_daily"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up DHE weather entities from a config entry."""
    runtime = get_runtime_data(hass, entry)
    async_add_entities([
        StiebelDHEWeather(
            entry_id=entry.entry_id,
            name=runtime.name,
            client=runtime.client,
        )
    ])


class StiebelDHEWeather(StiebelDHEEntityMixin, WeatherEntity):
    """Weather forecast provided by the DHE app protocol."""

    _attr_has_entity_name = True
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_should_poll = False
    _attr_supported_features = WeatherEntityFeature.FORECAST_DAILY
    _attr_translation_key = "weather"
    _unrecorded_attributes = frozenset({
        "favorite_locations",
        "forecast_results",
        "int_names",
    })

    def __init__(self, entry_id: str, name: str, client: DHEClient) -> None:
        """Initialize the DHE weather entity."""
        self._init_dhe_entity(
            entry_id=entry_id,
            key="weather",
            name=name,
            client=client,
        )
        self._attr_available = False
        self._attr_condition: str | None = None
        self._attr_name: str | None = None
        self._attr_extra_state_attributes = {"weather_path": "ste.app.weather"}
        self._attr_native_temperature: float | None = None
        self._client_available = client.available
        self._forecast: list[Forecast] = []
        self._cancel_period_timer: Callable[[], None] | None = None
        self._have_weather_state = False
        self._forecast_listener_update_task: asyncio.Task[Any] | None = None
        self._forecast_listener_update_pending = False
        self._forecast_subscription_counts: dict[ForecastType, int] = {}

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep device subscriptions active when the entity ID changes in place."""
        super().async_entity_id_changed(old_entity_id)

    async def async_added_to_hass(self) -> None:
        """Subscribe to DHE weather updates."""
        self.async_on_remove(
            self._client.add_weather_callback(self._handle_client_weather)
        )
        self.async_on_remove(
            self._client.add_availability_callback(self._handle_availability_update)
        )
        self.async_on_remove(self._cancel_forecast_listener_update)
        self.async_on_remove(self._stop_period_timer)
        self._apply_weather_state(self._client.last_weather_state)
        self._sync_period_timer()

    @callback
    def _handle_client_weather(self, state: dict[str, Any]) -> None:
        self._handle_weather_update(state)
        self._sync_period_timer()

    def _sync_period_timer(self) -> None:
        if not self._forecast:
            self._stop_period_timer()
        elif self._cancel_period_timer is None:
            self._cancel_period_timer = async_track_time_change(
                self.hass, self._handle_period_change, hour=(0, 12, 18), minute=0, second=0
            )

    @callback
    def _stop_period_timer(self) -> None:
        if self._cancel_period_timer is not None:
            self._cancel_period_timer()
            self._cancel_period_timer = None

    @callback
    def _handle_period_change(self, _now: datetime) -> None:
        self._handle_client_weather(self._client.last_weather_state)

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Return daily weather forecast."""
        return list(self._forecast) if self._forecast else None

    @callback
    def _async_subscription_started(self, forecast_type: ForecastType) -> None:
        """Track an active Home Assistant forecast subscription."""
        self._forecast_subscription_counts[forecast_type] = (
            self._forecast_subscription_counts.get(forecast_type, 0) + 1
        )

    @callback
    def _async_subscription_ended(self, forecast_type: ForecastType) -> None:
        """Stop tracking a Home Assistant forecast subscription."""
        remaining = self._forecast_subscription_counts.get(forecast_type, 0) - 1
        if remaining > 0:
            self._forecast_subscription_counts[forecast_type] = remaining
            return
        self._forecast_subscription_counts.pop(forecast_type, None)
        if forecast_type == "daily":
            self._forecast_listener_update_pending = False

    @callback
    def _handle_weather_update(self, state: dict[str, Any]) -> None:
        """Handle weather updates from the persistent client."""
        previous_forecast = self._forecast
        self._apply_weather_state(state)
        self._write_weather_state()
        if self._forecast != previous_forecast:
            self._schedule_forecast_listener_update()

    @callback
    def _handle_availability_update(self, available: bool) -> None:
        """Handle DHE connection availability updates."""
        self._client_available = available
        self._attr_available = connected_and_ready(
            self._client_available,
            self._have_weather_state,
        )
        self._write_weather_state()

    def _write_weather_state(self, *, force: bool = False) -> bool:
        """Publish changed HA state, including attributes excluded from history."""
        return self._write_if_changed(self._weather_write_signature(), self.async_write_ha_state, force=force)

    def _weather_write_signature(self) -> tuple[Any, ...]:
        """Return stable weather fields that should trigger a state write."""
        return (
            self._attr_available,
            self._attr_condition,
            self._attr_native_temperature,
            self._attr_name,
            list(self._forecast),
            deepcopy(self._attr_extra_state_attributes),
        )

    def _schedule_forecast_listener_update(self) -> None:
        if not self._has_forecast_listeners():
            self._forecast_listener_update_pending = False
            return

        task = self._forecast_listener_update_task
        if task is not None and not task.done():
            self._forecast_listener_update_pending = True
            return

        self._forecast_listener_update_pending = False
        task = create_background_task(
            self.hass,
            self.async_update_listeners(("daily",)),
            "stiebel_dhe_connect_weather_listener_update",
        )
        self._forecast_listener_update_task = task
        task.add_done_callback(self._handle_forecast_listener_update_done)

    def _has_forecast_listeners(self) -> bool:
        """Return whether HA has any forecast listeners to notify."""
        return self._forecast_subscription_counts.get("daily", 0) > 0

    def _handle_forecast_listener_update_done(
        self,
        done_task: asyncio.Task[Any],
    ) -> None:
        """Clear forecast-listener task state and coalesce pending updates."""
        if self._forecast_listener_update_task is done_task:
            self._forecast_listener_update_task = None
        try:
            done_task.result()
        except asyncio.CancelledError:
            return
        except Exception:
            _LOGGER.debug("DHE weather forecast listener update failed", exc_info=True)

        if self._forecast_listener_update_pending:
            self._forecast_listener_update_pending = False
            self._schedule_forecast_listener_update()

    def _cancel_forecast_listener_update(self) -> None:
        """Cancel a pending forecast-listener update when the entity is removed."""
        self._forecast_listener_update_pending = False
        task = self._forecast_listener_update_task
        self._forecast_listener_update_task = None
        if task is not None and not task.done():
            task.cancel()

    def _apply_weather_state(self, state: dict[str, Any]) -> None:
        if not state:
            self._reset_weather_state()
            return

        now = dt_util.now()
        local_date = now.date().isoformat()
        days = [
            day for day in weather_model.forecast_source_days(state)
            if not day.get("date") or str(day["date"]) >= local_date
        ]
        location = state.get("location")
        has_location = isinstance(location, dict) and bool(location)
        if not days and not has_location:
            self._reset_weather_state()
            return

        today = next((day for day in days if day.get("date") == local_date), {})
        if not today and days and not days[0].get("date"):
            today = days[0]
        self._attr_condition = weather_model.current_condition_from_day(today, now=now)
        self._attr_native_temperature = weather_model.current_temperature(today, now=now)
        self._forecast = [
            cast("Forecast", forecast)
            for day in days
            if (
                forecast := weather_model.forecast_from_day(
                    day,
                    time_zone=now.tzinfo,
                )
            )
            is not None
        ]
        self._attr_name = weather_model.weather_entity_name(state)
        self._attr_extra_state_attributes = weather_model.weather_attributes(
            state,
            today,
            [dict(forecast) for forecast in self._forecast],
            now=now,
        )
        self._have_weather_state = (
            has_location
            or self._attr_condition is not None
            or self._attr_native_temperature is not None
            or bool(self._forecast)
        )
        self._attr_available = connected_and_ready(
            self._client_available,
            self._have_weather_state,
        )

    def _reset_weather_state(self) -> None:
        """Reset entity state to unavailable."""
        self._have_weather_state = False
        self._attr_available = False
        self._attr_condition = None
        self._attr_name = None
        self._attr_native_temperature = None
        self._forecast = []
        self._attr_extra_state_attributes = {"weather_path": "ste.app.weather"}
