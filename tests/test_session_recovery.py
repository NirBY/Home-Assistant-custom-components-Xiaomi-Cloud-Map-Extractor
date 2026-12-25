"""Only persist a replacement session for the same account and vacuum."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.xiaomi_cloud_map_extractor import connector as maps


@pytest.fixture
def recovery():
    settings = SimpleNamespace(
        username="example", password="example", mac="00:11:22:33:44:55", token="fake",
        server="de", device_id="42", used_api=None,
    )
    previous = SimpleNamespace(user_id="same", device_id="client")
    source = maps.XiaomiCloudMapExtractorConnector(Mock(), settings, previous)
    source.persist_session = AsyncMock()
    source._update_once = AsyncMock(side_effect=[maps.ServiceTokenExpired(), None])
    with patch.object(maps, "XiaomiCloudConnector") as factory:
        candidate = factory.return_value
        candidate.login_with_credentials = AsyncMock()
        candidate.is_authenticated.return_value = True
        candidate.to_config.return_value = SimpleNamespace(user_id="same")
        yield source, candidate


async def test_save_after_map_once(recovery):
    source, candidate = recovery
    source._map_cache.map_image = b"example"
    await source._update()
    source.persist_session.assert_awaited_once_with(candidate.to_config.return_value)
    source._update_once.side_effect = maps.ServiceTokenExpired()
    with pytest.raises(maps.FailedLoginException):
        await source._update()
    candidate.login_with_credentials.assert_awaited_once()


async def test_qr_only_account_requires_interactive_login(recovery):
    source, candidate = recovery
    source._config.password = None
    with pytest.raises(maps.ServiceTokenExpired):
        await source._update()
    candidate.login_with_credentials.assert_not_awaited()
    source.persist_session.assert_not_awaited()


async def test_no_account_switch(recovery):
    source, candidate = recovery
    candidate.to_config.return_value.user_id = "different"
    with pytest.raises(maps.FailedLoginException):
        await source._update()
    source.persist_session.assert_not_awaited()


async def test_no_session_saved_without_map(recovery):
    source, _ = recovery
    await source._update()
    source.persist_session.assert_not_awaited()


@pytest.mark.parametrize("field", ["mac", "token", "device_id"])
async def test_no_device_switch(recovery, field):
    source, candidate = recovery
    source._cloud_connector = candidate
    source._pending_session = candidate.to_config.return_value
    details = dict(mac="00:11:22:33:44:55", token="fake", device_id="42")
    details[field] = "00:11:22:33:44:56"
    candidate.get_device_details = AsyncMock(return_value=SimpleNamespace(**details))
    with pytest.raises(maps.InvalidDeviceTokenException):
        await source._initialize()
    source.persist_session.assert_not_awaited()
