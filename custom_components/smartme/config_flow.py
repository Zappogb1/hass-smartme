import voluptuous as vol
from homeassistant.config_entries import SOURCE_IMPORT, ConfigFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from aiohttp import ClientError, ClientResponseError, BasicAuth

from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_FRIENDLY_NAME,
    CONF_USERNAME,
    CONF_PASSWORD,
)

from .const import DOMAIN


class SmartmeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._username = None
        self._password = None
        self._discovered_devices = {}
        self._data = {}

    async def _fetch_devices(self, username, password):
        """Fetch the account's device list. Raises ClientResponseError/ClientError."""
        websession = async_get_clientsession(self.hass)
        async with websession.get(
            url="https://api.smart-me.com/Devices",
            auth=BasicAuth(username, password),
        ) as response:
            response.raise_for_status()
            return await response.json()

    async def async_step_user(self, formdata=None):
        """Entry point. If an account is already configured, offer a choice
        between reusing it or adding a new one; otherwise go straight to
        entering new credentials."""
        if self.hass.config_entries.async_entries(DOMAIN):
            return self.async_show_menu(
                step_id="user",
                menu_options=["account_existing", "account_new"],
            )
        return await self.async_step_account_new(formdata)

    async def async_step_account_new(self, formdata=None):
        """New account: ask for credentials, then let the user pick one device."""
        if formdata is not None:
            self._username = formdata[CONF_USERNAME]
            self._password = formdata[CONF_PASSWORD]
            try:
                devices = await self._fetch_devices(self._username, self._password)
            except ClientResponseError:
                return self.async_abort(reason="authentication")
            except ClientError:
                return self.async_abort(reason="connenction")
            self._discovered_devices = {d["Id"]: d["Name"] for d in devices}
            return await self.async_step_device(None)

        return self.async_show_form(
            step_id="account_new",
            data_schema=vol.Schema({
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
            }),
        )

    async def async_step_device(self, formdata=None):
        if formdata is not None:
            deviceid = formdata[CONF_DEVICE_ID]
            await self.async_set_unique_id(deviceid, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            self._data[CONF_DEVICE_ID] = deviceid
            self._data[CONF_FRIENDLY_NAME] = self._discovered_devices[deviceid]
            self._data[CONF_USERNAME] = self._username
            self._data[CONF_PASSWORD] = self._password
            return self.async_create_entry(title=self._discovered_devices[deviceid], data=self._data)

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="device", data_schema=vol.Schema(
                {vol.Required(CONF_DEVICE_ID): vol.In(self._discovered_devices)}
            ),
        )

    async def async_step_account_existing(self, formdata=None):
        """Existing account: reuse stored credentials and automatically add
        every device of that account which isn't configured yet (with all
        its entities), so you don't have to re-enter credentials or pick
        devices one by one when adding new ones."""
        accounts = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            accounts[entry.data[CONF_USERNAME]] = entry.data[CONF_PASSWORD]

        if formdata is None and len(accounts) > 1:
            return self.async_show_form(
                step_id="account_existing",
                data_schema=vol.Schema({vol.Required(CONF_USERNAME): vol.In(list(accounts))}),
            )

        username = formdata[CONF_USERNAME] if formdata is not None else next(iter(accounts))
        password = accounts[username]

        try:
            devices = await self._fetch_devices(username, password)
        except ClientResponseError:
            return self.async_abort(reason="authentication")
        except ClientError:
            return self.async_abort(reason="connenction")

        configured_ids = {
            entry.unique_id for entry in self.hass.config_entries.async_entries(DOMAIN)
        }
        new_devices = [d for d in devices if d["Id"] not in configured_ids]

        if not new_devices:
            return self.async_abort(reason="no_new_devices")

        # Create all but the first device through a separate import flow
        # (async_create_entry may only be called once per flow instance).
        for device in new_devices[1:]:
            await self.hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": SOURCE_IMPORT},
                data={
                    CONF_DEVICE_ID: device["Id"],
                    CONF_FRIENDLY_NAME: device["Name"],
                    CONF_USERNAME: username,
                    CONF_PASSWORD: password,
                },
            )

        first = new_devices[0]
        await self.async_set_unique_id(first["Id"], raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=first["Name"],
            data={
                CONF_DEVICE_ID: first["Id"],
                CONF_FRIENDLY_NAME: first["Name"],
                CONF_USERNAME: username,
                CONF_PASSWORD: password,
            },
        )

    async def async_step_import(self, import_info):
        """Used by async_step_account_existing to add further devices
        without additional UI interaction."""
        await self.async_set_unique_id(import_info[CONF_DEVICE_ID], raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=import_info[CONF_FRIENDLY_NAME], data=import_info)
