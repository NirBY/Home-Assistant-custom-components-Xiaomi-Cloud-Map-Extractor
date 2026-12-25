import logging
from datetime import timedelta
from typing import Self

from aiohttp import ClientConnectionError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .connector import XiaomiCloudMapExtractorConnector
from .connector.model import XiaomiCloudMapExtractorData
from .connector.utils.exceptions import (
    XiaomiCloudMapExtractorException,
    FailedConnectionException,
    FailedLoginException,
    TwoFactorAuthRequiredException,
    InvalidDeviceTokenException,
    InvalidCredentialsException,
    CaptchaRequiredException,
    DeviceNotFoundException,
)
from .const import DOMAIN, DEFAULT_UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)


class XiaomiCloudMapExtractorDataUpdateCoordinator(DataUpdateCoordinator[XiaomiCloudMapExtractorData]):

    def __init__(
            self: Self,
            hass: HomeAssistant,
            connector: XiaomiCloudMapExtractorConnector,
            entry: ConfigEntry,
    ) -> None:
        self.connector = connector
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=DEFAULT_UPDATE_INTERVAL,
                         update_method=self.update_data)

    async def update_data(self: Self) -> XiaomiCloudMapExtractorData:
        try:
            result = await self.connector.get_data()
            self.update_interval = DEFAULT_UPDATE_INTERVAL
            return result
        except (FailedConnectionException, ClientConnectionError, TimeoutError, DeviceNotFoundException) as err:
            # A missing model can result from an empty or incomplete cloud
            # inventory. Let HA retry setup without invalidating the login.
            self.update_interval = min((self.update_interval or DEFAULT_UPDATE_INTERVAL) * 2, timedelta(minutes=2))
            if isinstance(err, DeviceNotFoundException):
                raise UpdateFailed("Vacuum unavailable in Xiaomi Cloud. Check the device and region. Retrying discovery.") from err
            cause = err.base_exception if isinstance(err, FailedConnectionException) else err
            raise UpdateFailed(f"Map connection interrupted ({type(cause).__name__})") from err
        except (
                FailedLoginException,
                InvalidCredentialsException,
                InvalidDeviceTokenException,
                TwoFactorAuthRequiredException,
                CaptchaRequiredException,
        ) as err:
            # Challenges can contain account URLs and headers.
            raise ConfigEntryAuthFailed(f"Xiaomi authentication required ({type(err).__name__})") from err
        except XiaomiCloudMapExtractorException as err:
            _LOGGER.error(err)
            raise UpdateFailed(err) from err

    async def force_update_data(self) -> None:
        self.connector.force_refresh()
        await self.async_request_refresh()

    async def set_auto_updating(self, updating: bool) -> None:
        self.connector.set_auto_updating(updating)

    def is_auto_updating(self) -> bool:
        return self.connector.is_auto_updating()
