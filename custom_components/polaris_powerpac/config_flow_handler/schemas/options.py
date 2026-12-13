"""Options flow schemas."""

from collections.abc import Mapping
from typing import Any

import probatio

from custom_components.polaris_powerpac.const import (
    CONF_BLOCK_OVERDUE_DAYS,
    CONF_DUE_SOON_DAYS,
    CONF_STATUS_OVERRIDES,
    DEFAULT_DUE_SOON_DAYS,
)
from homeassistant.helpers import selector


def get_options_schema(defaults: Mapping[str, Any]) -> probatio.Schema:
    """
    Build the options form schema.

    Args:
        defaults: The values to pre-fill; the status overrides already written as text.

    Returns:
        The probatio schema for the options form.

    """
    return probatio.Schema(
        {
            probatio.Optional(
                CONF_STATUS_OVERRIDES,
                default=defaults.get(CONF_STATUS_OVERRIDES, ""),
            ): selector.TextSelector(),
            probatio.Optional(
                CONF_DUE_SOON_DAYS,
                default=defaults.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1,
                    max=14,
                    step=1,
                    unit_of_measurement="days",
                    mode=selector.NumberSelectorMode.BOX,
                ),
            ),
            probatio.Optional(
                CONF_BLOCK_OVERDUE_DAYS,
                default=defaults.get(CONF_BLOCK_OVERDUE_DAYS, 0),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0,
                    max=365,
                    step=1,
                    unit_of_measurement="days",
                    mode=selector.NumberSelectorMode.BOX,
                ),
            ),
        },
    )


__all__ = ["get_options_schema"]
