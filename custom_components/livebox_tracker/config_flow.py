"""Config flow to set up the Livebox Tracker integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_SUPABASE_KEY, CONF_SUPABASE_URL, DOMAIN, REQUEST_TIMEOUT

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SUPABASE_URL): str,
        vol.Required(CONF_SUPABASE_KEY): str,
    }
)


async def validate_supabase(url: str, key: str, session) -> None:
    """Raise ValueError if the Supabase project cannot be reached."""
    base = url.rstrip("/")
    test_url = f"{base}/rest/v1/ha_livebox_devices?select=mac&limit=1"
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    try:
        response = await session.get(test_url, headers=headers, timeout=REQUEST_TIMEOUT)
    except Exception as err:  # network/DNS failure
        _LOGGER.debug("Supabase connection failed: %s", err)
        raise ValueError("cannot_connect") from err
    if response.status == 401:
        raise ValueError("invalid_auth")
    if response.status == 404:
        # Project reachable but views missing — still allow, user may not have
        # run the collector yet; sensors will simply show no devices.
        return
    if response.status != 200:
        raise ValueError("cannot_connect")


class LiveboxTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            session = async_get_clientsession(self.hass)
            try:
                await validate_supabase(
                    user_input[CONF_SUPABASE_URL], user_input[CONF_SUPABASE_KEY], session
                )
            except ValueError as err:
                errors["base"] = str(err)
            except Exception:  # unexpected
                _LOGGER.exception("Unexpected error validating Supabase")
                errors["base"] = "cannot_connect"
            if not errors:
                return self.async_create_entry(
                    title="Livebox Tracker", data=user_input, unique_id=DOMAIN
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return LiveboxTrackerOptionsFlow(config_entry)


class LiveboxTrackerOptionsFlow(config_entries.OptionsFlow):
    """Options: nothing configurable yet, keep the flow simple."""

    async def async_step_init(self, user_input=None):
        return self.async_create_entry(title="", data={})
