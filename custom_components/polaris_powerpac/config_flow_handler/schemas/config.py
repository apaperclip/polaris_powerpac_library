"""Config flow schemas for the user, name, rename, reauth and reconfigure steps."""

import probatio

from custom_components.polaris_powerpac.const import CONF_CARD_NUMBER, CONF_LIBRARY_NAME, CONF_PIN
from homeassistant.const import CONF_NAME, CONF_URL
from homeassistant.helpers import selector

_URL_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL))
_CARD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT, autocomplete="username"),
)
_PIN_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD, autocomplete="current-password"),
)
_TEXT_SELECTOR = selector.TextSelector()


def get_user_schema() -> probatio.Schema:
    """
    Build the schema for the user step: where the catalog is, and the card to log in with.

    Returns:
        The probatio schema for the catalog and card form.

    """
    return probatio.Schema(
        {
            probatio.Required(CONF_URL): _URL_SELECTOR,
            probatio.Required(CONF_CARD_NUMBER): _CARD_SELECTOR,
            probatio.Required(probatio.Secret(CONF_PIN)): _PIN_SELECTOR,
        },
    )


def get_name_schema(*, ask_library_name: bool) -> probatio.Schema:
    """
    Build the schema for naming the card.

    Args:
        ask_library_name: Whether another card comes from a different catalog, so the library name is needed to
            tell them apart.

    Returns:
        The probatio schema for the naming form.

    """
    fields: dict[probatio.Marker, selector.TextSelector] = {probatio.Required(CONF_NAME): _TEXT_SELECTOR}
    if ask_library_name:
        fields[probatio.Required(CONF_LIBRARY_NAME)] = _TEXT_SELECTOR
    return probatio.Schema(fields)


def get_rename_schema() -> probatio.Schema:
    """
    Build the schema for renaming a card from another catalog.

    Returns:
        The probatio schema for one card's name.

    """
    return probatio.Schema({probatio.Required(CONF_NAME): _TEXT_SELECTOR})


def get_reauth_schema() -> probatio.Schema:
    """
    Build the schema for the reauth step: the card stays, only the PIN is asked again.

    Returns:
        The probatio schema for the PIN form.

    """
    return probatio.Schema({probatio.Required(probatio.Secret(CONF_PIN)): _PIN_SELECTOR})


def get_reconfigure_schema() -> probatio.Schema:
    """
    Build the schema for the reconfigure step: the catalog address and the PIN of the same card.

    Returns:
        The probatio schema for the reconfigure form.

    """
    return probatio.Schema(
        {
            probatio.Required(CONF_URL): _URL_SELECTOR,
            probatio.Required(probatio.Secret(CONF_PIN)): _PIN_SELECTOR,
        },
    )


__all__ = [
    "get_name_schema",
    "get_reauth_schema",
    "get_reconfigure_schema",
    "get_rename_schema",
    "get_user_schema",
]
