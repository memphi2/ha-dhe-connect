"""Tests for media-player helper behavior."""

from __future__ import annotations

import importlib
import types
import unittest
from unittest.mock import AsyncMock, Mock


def _load_media_player_module():
    return importlib.import_module("custom_components.stiebel_dhe_connect.media_player")


class TestMediaPlayerHelpers(unittest.IsolatedAsyncioTestCase):
    """Validate radio source helper behavior."""

    def test_current_source_index_matches_station_id(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._attr_source = None
        player._attr_media_content_id = "2"
        player._sources_by_option = {
            "WDR 2 (1)": {"Id": 1, "Name": "WDR 2"},
            "WDR 2 (2)": {"Id": 2, "Name": "WDR 2"},
        }

        index = player._current_source_index(list(player._sources_by_option))

        self.assertEqual(index, 1)

    def test_current_source_index_prefers_selected_source(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._attr_source = "WDR 2"
        player._attr_media_content_id = "999"
        player._sources_by_option = {
            "Radio Essen": {"Id": 971, "Name": "Radio Essen"},
            "WDR 2": {"Id": 3, "Name": "WDR 2"},
        }

        index = player._current_source_index(list(player._sources_by_option))

        self.assertEqual(index, 1)

    async def test_turn_off_sets_off_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._client = types.SimpleNamespace(
            available=True,
            set_radio_play=AsyncMock(return_value=False),
        )
        player.async_write_ha_state = Mock()

        await player.async_turn_off()

        player._client.set_radio_play.assert_awaited_once_with(False)
        self.assertEqual(player._attr_state, media_player.MediaPlayerState.OFF)
        self.assertTrue(player._radio_off_requested)
        player.async_write_ha_state.assert_called_once()

    async def test_pause_keeps_paused_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._client = types.SimpleNamespace(
            available=True,
            set_radio_play=AsyncMock(return_value=False),
        )
        player.async_write_ha_state = Mock()

        await player.async_media_pause()

        player._client.set_radio_play.assert_awaited_once_with(False)
        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PAUSED)
        self.assertFalse(player._radio_off_requested)

    async def test_source_selection_clears_requested_off_state(self) -> None:
        media_player = _load_media_player_module()
        station = {"Id": 2, "Name": "WDR 2"}
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._client = types.SimpleNamespace(
            available=True,
            select_radio_station=AsyncMock(return_value=None)
        )
        player._sources_by_option = {"WDR 2": station}
        player._radio_off_requested = True
        player._attr_available = False
        player.async_write_ha_state = Mock()

        await player.async_select_source("WDR 2")

        player._client.select_radio_station.assert_awaited_once_with(station)
        self.assertEqual(player._attr_source, "WDR 2")
        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PLAYING)
        self.assertFalse(player._radio_off_requested)
        player.async_write_ha_state.assert_called_once()

    async def test_failed_volume_action_raises_homeassistant_error(self) -> None:
        media_player = _load_media_player_module()
        from homeassistant.exceptions import HomeAssistantError

        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._client = types.SimpleNamespace(
            available=True,
            set_radio_volume=AsyncMock(
                side_effect=media_player.DHEError("write failed")
            )
        )
        player.async_write_ha_state = Mock()

        with self.assertRaisesRegex(
            HomeAssistantError,
            "Could not set DHE radio volume",
        ):
            await player.async_set_volume_level(0.5)

    async def test_unavailable_play_action_raises_without_client_call(self) -> None:
        media_player = _load_media_player_module()
        from homeassistant.exceptions import HomeAssistantError

        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        set_radio_play = AsyncMock(return_value=True)
        player._client = types.SimpleNamespace(
            available=False,
            set_radio_play=set_radio_play,
        )
        player.async_write_ha_state = Mock()

        with self.assertRaisesRegex(
            HomeAssistantError,
            "DHE is unavailable",
        ):
            await player.async_media_play()

        set_radio_play.assert_not_awaited()

    def test_playback_update_preserves_requested_off_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._radio_off_requested = True

        player._apply_playback_state({"play": False})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.OFF)

    def test_startup_playback_false_uses_off_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._radio_off_requested = False

        player._apply_playback_state({"play": False})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.OFF)

    def test_runtime_playback_false_keeps_paused_state_after_pause(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._radio_off_requested = False
        player._attr_state = media_player.MediaPlayerState.PAUSED

        player._apply_playback_state({"play": False})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PAUSED)

    async def test_startup_metadata_without_play_restores_previous_playing_state(
        self,
    ) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )

        async def _last_state():
            return types.SimpleNamespace(state="playing")

        player.async_get_last_state = _last_state

        await player._restore_playback_state()
        player._apply_playback_state({"favorites": [{"Id": 1, "Name": "Radio Test"}]})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PLAYING)
        self.assertFalse(player._radio_off_requested)

    async def test_startup_metadata_without_play_restores_previous_off_state(
        self,
    ) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )

        async def _last_state():
            return types.SimpleNamespace(state="off")

        player.async_get_last_state = _last_state

        await player._restore_playback_state()
        player._apply_playback_state({"favorites": [{"Id": 1, "Name": "Radio Test"}]})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.OFF)
        self.assertTrue(player._radio_off_requested)

    def test_startup_metadata_without_restore_uses_off_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )

        player._apply_playback_state({"favorites": [{"Id": 1, "Name": "Radio Test"}]})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.OFF)

    def test_metadata_without_play_preserves_runtime_state(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._attr_state = media_player.MediaPlayerState.PLAYING

        player._apply_playback_state({"favorites": [{"Id": 1, "Name": "Radio Test"}]})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PLAYING)

    def test_playback_update_clears_requested_off_state_when_playing(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._radio_off_requested = True

        player._apply_playback_state({"play": True})

        self.assertEqual(player._attr_state, media_player.MediaPlayerState.PLAYING)
        self.assertFalse(player._radio_off_requested)

    def test_radio_update_skips_duplicate_state_writes(self) -> None:
        media_player = _load_media_player_module()
        station = {"Id": 1, "Name": "Radio Test", "Country": "Germany"}
        state = {"play": False, "volume": 50, "station": station, "favorites": [station]}

        class _FakeClient:
            host = "127.0.0.1"
            port = 8443
            device_identifier = None
            available = True
            last_radio_state = state

        player = media_player.StiebelDHERadioMediaPlayer(
            entry_id="test-entry",
            name="Test DHE",
            client=_FakeClient(),
        )
        writes: list[str | None] = []
        player.async_write_ha_state = lambda: writes.append(player._attr_state)

        player._handle_radio_update(dict(state))
        player._handle_radio_update(dict(state))
        player._handle_availability_update(True)
        player._handle_availability_update(False)

        self.assertEqual(writes, [media_player.MediaPlayerState.OFF, media_player.MediaPlayerState.OFF])
        self.assertFalse(player._attr_available)

    def test_radio_write_signature_includes_unrecorded_favorite_payload(self) -> None:
        media_player = _load_media_player_module()
        player = media_player.StiebelDHERadioMediaPlayer.__new__(
            media_player.StiebelDHERadioMediaPlayer
        )
        player._attr_available = True
        player._attr_state = media_player.MediaPlayerState.PLAYING
        player._attr_volume_level = 0.5
        player._attr_source = "Radio Test"
        player._attr_source_list = ["Radio Test"]
        player._attr_media_content_id = "1"
        player._attr_media_content_type = "music"
        player._attr_media_title = "Title"
        player._attr_media_artist = "Artist"
        player._radio_off_requested = False
        player._attr_extra_state_attributes = {
            "radio_path": "ste.app.radio",
            "favorite_count": 1,
            "favorites": [{"id": 1, "name": "Radio Test"}],
        }

        first_signature = player._radio_write_signature()
        player._attr_extra_state_attributes["favorites"][0]["id"] = 2

        self.assertIn("favorites", player._unrecorded_attributes)
        self.assertNotEqual(first_signature, player._radio_write_signature())

    def test_radio_metadata_does_not_request_external_artwork(self) -> None:
        media_player = _load_media_player_module()
        client = types.SimpleNamespace(
            host="example.invalid", port=8443, available=True, last_device_info={},
        )
        player = media_player.StiebelDHERadioMediaPlayer("entry", "Test", client)
        player._apply_station_media({}, {"Name": "Radio", "Logo175Url": "//example.invalid/logo"})
        self.assertIsNone(player.media_image_url)
        self.assertEqual(player.media_artist, "Radio")

    def test_favorite_id_change_is_published_once_even_with_same_name(self) -> None:
        media_player = _load_media_player_module()
        client = types.SimpleNamespace(
            host="example.invalid", port=8443, available=True, last_device_info={},
        )
        player = media_player.StiebelDHERadioMediaPlayer("test-entry", "Test", client)
        player.async_write_ha_state = Mock()
        state = {"play": False, "volume": 30, "favorites": [{"Id": 1, "Name": "Station A"}]}
        player._handle_radio_update(state)
        player.async_write_ha_state.reset_mock()
        state["favorites"][0]["Id"] = 2
        player._handle_radio_update(state)
        player._handle_radio_update(state)
        player.async_write_ha_state.assert_called_once()
        self.assertEqual(player._attr_extra_state_attributes["favorites"], [{"id": 2, "name": "Station A"}])

    def test_radio_source_fallback_is_bounded_without_favorites(self) -> None:
        radio = importlib.import_module("custom_components.stiebel_dhe_connect.radio_mapping")
        sources: dict[str, dict[str, object]] = {}

        for station_id in range(radio.MAX_FALLBACK_SOURCE_OPTIONS + 10):
            sources = radio.source_option_map_for_state(
                {
                    "station": {
                        "Id": station_id,
                        "Name": f"Station {station_id}",
                    }
                },
                sources,
            )

        self.assertEqual(len(sources), radio.MAX_FALLBACK_SOURCE_OPTIONS)
        self.assertIn("Station 25", sources)
        self.assertNotIn("Station 0", sources)


if __name__ == "__main__":
    unittest.main()
