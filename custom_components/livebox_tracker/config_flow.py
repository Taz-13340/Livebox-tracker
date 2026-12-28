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


def normalize_supabase_url(url: str) -> str:
    """Accept the common URL variants and return the project base URL.

    Users paste the dashboard URL (https://supabase.com/dashboard/project/xyz),
    a database URL (postgres://...), or forget https://. All are fixed here.
    """
    url = url.strip().rstrip("/")

    # Dashboard URL variant: https://supabase.com/dashboard/project/<ref>
    if "/dashboard/project/" in url:
        ref = url.split("/dashboard/project/")[-1].split("/")[0]
        url = f"https://{ref}.supabase.co"

    # postgres://... or postgresql://... DB connection string -> project ref
    if url.startswith("postgres"):
        if ".supabase.co" in url or ".supabase.com" in url:
            host = url.split("//", 1)[-1].split("?")[0]
            # host is like db.xyz.supabase.co
            parts = host.split(".")
            if len(parts) >= 3 and parts[1] != "supabase":
                ref = parts[1]
            else:
                ref = parts[0]
            url = f"https://{ref}.supabase.co"
        else:
            return ""
    elif ".supabase.co" not in url and ".supabase.com" not in url:
        # Maybe just the project ref: "abcdefghijklmnop"
        if url and "/" not in url and "." not in url and url.isalnum() and len(url) == 20:
            url = f"https://{url}.supabase.co"
        else:
            return ""

    if not url.startswith("http"):
        url = f"https://{url}"
    if ".supabase.co" not in url and ".supabase.com" not in url:
        return ""
    return url

async def validate_supabase(url: str, key: str, session) -> None:
    """Raise ValueError if the Supabase project cannot be reached."""
    base = normalize_supabase_url(url)
    if not base:
        raise ValueError("invalid_url")
    test_url = f"{base}/rest/v1/ha_livebox_devices?select=mac&limit=1"
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    try:
        response = await session.get(test_url, headers=headers, timeout=REQUEST_TIMEOUT)
    except Exception as err:  # network/DNS failure
        _LOGGER.debug("Supabase connection failed: %s", err)
        raise ValueError("cannot_connect") from err
    if response.status in (401, 403):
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
                # Store the normalized URL so the reader always gets a clean base
                user_input[CONF_SUPABASE_URL] = normalize_supabase_url(
                    user_input[CONF_SUPABASE_URL]
                )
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
