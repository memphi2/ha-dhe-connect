"""Tests for eco flow limit command normalization."""

from __future__ import annotations

import types
import unittest
from unittest.mock import AsyncMock

from custom_components.stiebel_dhe_connect import client_commands, protocol


class TestClientCommandsEcoFlow(unittest.IsolatedAsyncioTestCase):
    """Verify eco flow limit values are normalized to supported writes."""

    async def test_set_eco_flow_limit_rounds_half_up_and_writes_raw_tenths(self) -> None:
        client = types.SimpleNamespace(write_odb_value=AsyncMock(return_value=9.0))

        result = await client_commands.DHEClientCommandsMixin.set_eco_flow_limit(
            client, 8.5
        )

        self.assertEqual(result, 9.0)
        client.write_odb_value.assert_awaited_once_with(
            protocol.ID_ECO_FLOW_LIMIT,
            90,
        )

    async def test_set_eco_flow_limit_clamps_to_allowed_range(self) -> None:
        low_client = types.SimpleNamespace(write_odb_value=AsyncMock(return_value=4.0))
        high_client = types.SimpleNamespace(write_odb_value=AsyncMock(return_value=15.0))

        await client_commands.DHEClientCommandsMixin.set_eco_flow_limit(
            low_client,
            3.2,
        )
        await client_commands.DHEClientCommandsMixin.set_eco_flow_limit(
            high_client,
            15.9,
        )

        low_client.write_odb_value.assert_awaited_once_with(
            protocol.ID_ECO_FLOW_LIMIT,
            40,
        )
        high_client.write_odb_value.assert_awaited_once_with(
            protocol.ID_ECO_FLOW_LIMIT,
            150,
        )


if __name__ == "__main__":
    unittest.main()
