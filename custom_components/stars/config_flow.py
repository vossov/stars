"""Config flow voor Stars.

De integratie heeft niets nodig om te starten: de locatie staat al in Home
Assistant zelf. Het toevoegscherm bevestigt daarom alleen. Wat je wél kunt
bijstellen staat in het optiescherm en komt terecht in
`ConfigEntry.options`.
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)

from .const import (
    CONF_EXTRA_LANDMARKS,
    CONF_LANDMARK_MAX,
    CONF_PASS_DAYS,
    CONF_PASS_MIN_ALT,
    CONF_RADIUS_KM,
    CONF_SATELLITES,
    CONF_SCAN_MINUTES,
    DOMAIN,
    MAX_LANDMARK_MAX,
    MAX_PASS_DAYS,
    MAX_PASS_MIN_ALT,
    MAX_RADIUS_KM,
    MAX_SCAN_MINUTES,
    MIN_LANDMARK_MAX,
    MIN_PASS_DAYS,
    MIN_PASS_MIN_ALT,
    MIN_RADIUS_KM,
    MIN_SCAN_MINUTES,
    NAME,
    OPTION_DEFAULTS,
)


def _aantal(minimum: int, maximum: int):
    """Geheel getal binnen grenzen."""
    return vol.All(vol.Coerce(int), vol.Range(min=minimum, max=maximum))


class StarsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Toevoegen via Instellingen → Apparaten & Services."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Eén bevestiging; er valt niets in te vullen."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})

        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))

    @staticmethod
    def async_get_options_flow(config_entry) -> StarsOptionsFlow:
        """Het optiescherm achter de knop Configureren."""
        return StarsOptionsFlow()


class StarsOptionsFlow(OptionsFlow):
    """Instellingen die anders als constante in sensor.py zouden staan."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        huidig = {**OPTION_DEFAULTS, **dict(self.config_entry.options)}

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_RADIUS_KM, default=huidig[CONF_RADIUS_KM]
                ): _aantal(MIN_RADIUS_KM, MAX_RADIUS_KM),
                vol.Optional(
                    CONF_LANDMARK_MAX, default=huidig[CONF_LANDMARK_MAX]
                ): _aantal(MIN_LANDMARK_MAX, MAX_LANDMARK_MAX),
                vol.Optional(
                    CONF_EXTRA_LANDMARKS, default=huidig[CONF_EXTRA_LANDMARKS]
                ): str,
                vol.Optional(
                    CONF_SATELLITES, default=huidig[CONF_SATELLITES]
                ): str,
                vol.Optional(
                    CONF_PASS_MIN_ALT, default=huidig[CONF_PASS_MIN_ALT]
                ): _aantal(MIN_PASS_MIN_ALT, MAX_PASS_MIN_ALT),
                vol.Optional(
                    CONF_PASS_DAYS, default=huidig[CONF_PASS_DAYS]
                ): _aantal(MIN_PASS_DAYS, MAX_PASS_DAYS),
                vol.Optional(
                    CONF_SCAN_MINUTES, default=huidig[CONF_SCAN_MINUTES]
                ): _aantal(MIN_SCAN_MINUTES, MAX_SCAN_MINUTES),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
