"""Retry incomplete inventory and preserve explicit Xiaomi session rejection."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.xiaomi_cloud_map_extractor import coordinator as updates
from custom_components.xiaomi_cloud_map_extractor.connector.xiaomi_cloud import connector as cloud


@pytest.fixture
def entry(hass):
    config = MockConfigEntry(domain=updates.DOMAIN)
    config.add_to_hass(hass)
    config.mock_state(hass, ConfigEntryState.SETUP_IN_PROGRESS)
    return config


@pytest.mark.parametrize(
    "failure",
    [
        updates.DeviceNotFoundException(),
        updates.FailedConnectionException(TimeoutError()),
        TimeoutError(),
    ],
)
async def test_missing_inventory_retries_and_recovers(hass, entry, failure):
    data = object()
    source = SimpleNamespace(get_data=AsyncMock(side_effect=[failure, data]))
    coordinator = updates.XiaomiCloudMapExtractorDataUpdateCoordinator(hass, source, entry)
    with pytest.raises(ConfigEntryNotReady):
        await coordinator.async_config_entry_first_refresh()
    assert coordinator.update_interval > updates.DEFAULT_UPDATE_INTERVAL
    await coordinator.async_config_entry_first_refresh()
    assert coordinator.data is data
    assert coordinator.update_interval == updates.DEFAULT_UPDATE_INTERVAL


@pytest.mark.parametrize(
    "failure",
    [updates.FailedLoginException(), updates.InvalidDeviceTokenException()],
)
async def test_explicit_rejection_still_requires_login(hass, entry, failure):
    source = SimpleNamespace(get_data=AsyncMock(side_effect=failure))
    coordinator = updates.XiaomiCloudMapExtractorDataUpdateCoordinator(hass, source, entry)
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator.async_config_entry_first_refresh()


@pytest.mark.parametrize(
    "failure",
    [updates.FailedLoginException(), updates.FailedConnectionException(TimeoutError())],
)
async def test_configured_region_preserves_failure(failure):
    connector = object.__new__(cloud.XiaomiCloudConnector)
    connector.execute_api_call_encrypted = AsyncMock(side_effect=failure)
    with pytest.raises(type(failure)):
        await connector.get_device_details("42", "cn")


async def test_setup_scan_keeps_devices_from_other_regions():
    connector = object.__new__(cloud.XiaomiCloudConnector)
    target = object()
    connector._get_devices_from_server = AsyncMock(
        side_effect=[updates.FailedLoginException(), [target]]
    )
    with patch.object(cloud, "AVAILABLE_SERVERS", ["cn", "de"]):
        assert await connector.get_devices() == [target]
