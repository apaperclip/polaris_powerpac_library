"""Options flow for polaris_powerpac."""

from typing import Any

from aiopolaris_powerpac import HoldStatus

from custom_components.polaris_powerpac.const import (
    CONF_BLOCK_OVERDUE_DAYS,
    CONF_DUE_SOON_DAYS,
    CONF_STATUS_OVERRIDES,
    DEFAULT_DUE_SOON_DAYS,
)
from homeassistant import config_entries

from .schemas import get_options_schema
from .validators import format_status_overrides, parse_status_overrides

STATUSES = ", ".join(status.value for status in HoldStatus if status is not HoldStatus.UNKNOWN)


class PolarisPowerpacOptionsFlow(config_entries.OptionsFlowWithReload):
    """Let the user say what their library's status labels mean, and when a book counts as due soon."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Show and process the options form.

        Returns:
            The form, or the stored options.

        """
        errors: dict[str, str] = {}
        placeholders = {"statuses": STATUSES, "pair": ""}

        if user_input is not None:
            try:
                overrides = parse_status_overrides(user_input.get(CONF_STATUS_OVERRIDES, ""))
            except ValueError as exception:
                errors[CONF_STATUS_OVERRIDES] = "invalid_status_overrides"
                placeholders["pair"] = str(exception)
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_STATUS_OVERRIDES: overrides,
                        CONF_DUE_SOON_DAYS: int(user_input.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS)),
                        CONF_BLOCK_OVERDUE_DAYS: int(user_input.get(CONF_BLOCK_OVERDUE_DAYS, 0)),
                    },
                )

        options = self.config_entry.options
        defaults = user_input or {
            CONF_STATUS_OVERRIDES: format_status_overrides(options.get(CONF_STATUS_OVERRIDES)),
            CONF_DUE_SOON_DAYS: options.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS),
            CONF_BLOCK_OVERDUE_DAYS: options.get(CONF_BLOCK_OVERDUE_DAYS, 0),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=get_options_schema(defaults),
            errors=errors,
            description_placeholders=placeholders,
        )


__all__ = ["PolarisPowerpacOptionsFlow"]
