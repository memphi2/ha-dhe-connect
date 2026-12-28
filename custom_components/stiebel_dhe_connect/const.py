"""Constants for DHE Connect."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "stiebel_dhe_connect"

CONF_TOKEN = "token"

DEFAULT_NAME = "DHE Connect"
DEFAULT_PORT = 8443

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.WATER_HEATER,
    Platform.MEDIA_PLAYER,
    Platform.WEATHER,
    Platform.SENSOR,
    Platform.SELECT,
    Platform.TEXT,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.BUTTON,
]
