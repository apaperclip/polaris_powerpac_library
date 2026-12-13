"""Config flow for polaris_powerpac — add a library card, re-login with a new PIN, and change its catalog address."""

from typing import TYPE_CHECKING, Any

from aiopolaris_powerpac import PolarisAuthError, PolarisConnectionError, PolarisError, PolarisNotCatalogError
from yarl import URL

from custom_components.polaris_powerpac.const import CONF_CARD_NUMBER, CONF_LIBRARY_NAME, CONF_PIN, DOMAIN, LOGGER
from homeassistant import config_entries
from homeassistant.const import CONF_NAME, CONF_URL
from homeassistant.helpers import device_registry as dr
from homeassistant.loader import async_get_loaded_integration

from .options_flow import PolarisPowerpacOptionsFlow
from .schemas import get_name_schema, get_reauth_schema, get_reconfigure_schema, get_rename_schema, get_user_schema
from .validators import card_suffix, card_unique_id, normalize_card_number, validate_login

if TYPE_CHECKING:
    from collections.abc import Mapping

DEFAULT_CARD_NAME = "Library card"


class PolarisPowerpacConfigFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """
    Add one library card.

    The steps: the catalog and card (validated by logging in once), the card's name, and — when the new card comes
    from another catalog than existing ones — the names of those cards, so their library can be added to them.
    """

    VERSION = 1

    def __init__(self) -> None:
        """Start with nothing collected."""
        self._data: dict[str, Any] = {}
        self._title = ""
        self._to_rename: list[config_entries.ConfigEntry] = []

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> PolarisPowerpacOptionsFlow:
        """
        Return the options flow for this handler.

        Returns:
            The options flow instance.

        """
        return PolarisPowerpacOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Ask for the catalog and the card, and log in once to check them.

        Returns:
            The form, or the naming step.

        """
        errors: dict[str, str] = {}
        placeholders = {"catalog_message": ""}

        if user_input is not None:
            card_number = normalize_card_number(user_input[CONF_CARD_NUMBER])
            await self.async_set_unique_id(card_unique_id(card_number))
            self._abort_if_unique_id_configured()

            url, errors, placeholders = await self._async_login(user_input[CONF_URL], card_number, user_input[CONF_PIN])
            if url is not None:
                self._data = {CONF_URL: url, CONF_CARD_NUMBER: card_number, CONF_PIN: user_input[CONF_PIN]}
                return await self.async_step_name()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                get_user_schema(),
                {key: value for key, value in (user_input or {}).items() if key != CONF_PIN},
            ),
            errors=errors,
            description_placeholders={
                **placeholders,
                "documentation_url": async_get_loaded_integration(self.hass, DOMAIN).documentation or "",
            },
        )

    async def async_step_name(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Name the card; the name becomes the device name and the start of its entity IDs.

        Returns:
            The form, the next card to rename, or the created entry.

        """
        others = self._other_catalog_entries()

        if user_input is not None:
            title = user_input[CONF_NAME].strip()
            if library_name := user_input.get(CONF_LIBRARY_NAME, "").strip():
                title = f"{title} {library_name}"
            self._title = title
            self._to_rename = others
            return await self.async_step_rename()

        return self.async_show_form(
            step_id="name",
            data_schema=self.add_suggested_values_to_schema(
                get_name_schema(ask_library_name=bool(others)),
                {CONF_NAME: await self._async_suggested_name()},
            ),
            description_placeholders={"card": card_suffix(self._data[CONF_CARD_NUMBER])},
        )

    async def async_step_rename(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Offer to add the library name to each card from another catalog, one card per form.

        Returns:
            The form for the next card, or the created entry.

        """
        if user_input is not None:
            self._rename_entry(self._to_rename.pop(0), user_input[CONF_NAME].strip())

        if not self._to_rename:
            return self.async_create_entry(title=self._title, data=self._data)

        entry = self._to_rename[0]
        return self.async_show_form(
            step_id="rename",
            data_schema=self.add_suggested_values_to_schema(get_rename_schema(), {CONF_NAME: entry.title}),
            description_placeholders={"name": entry.title, "catalog": URL(entry.data[CONF_URL]).host or ""},
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """
        Start reauthentication after the catalog refused the card or PIN.

        Returns:
            The result of the reauth_confirm step.

        """
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Ask for the card's current PIN and log in once with it.

        Returns:
            The form, or the abort that follows the entry update.

        """
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        placeholders = {"name": entry.title, "catalog_message": ""}

        if user_input is not None:
            await self._async_check_same_card(entry)
            url, errors, message = await self._async_login(
                entry.data[CONF_URL], entry.data[CONF_CARD_NUMBER], user_input[CONF_PIN]
            )
            placeholders |= message
            if url is not None:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PIN: user_input[CONF_PIN]})

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=get_reauth_schema(),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """
        Change the catalog address of the same card, checked with its stored PIN.

        A new PIN is not taken here: HA reserves login changes for reauth, which starts when the catalog refuses the
        stored one.

        Returns:
            The form, or the abort that follows the entry update.

        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        placeholders = {"name": entry.title, "catalog_message": ""}

        if user_input is not None:
            await self._async_check_same_card(entry)
            url, errors, message = await self._async_login(
                user_input[CONF_URL], entry.data[CONF_CARD_NUMBER], entry.data[CONF_PIN]
            )
            placeholders |= message
            if url is not None:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_URL: url})

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                get_reconfigure_schema(),
                {CONF_URL: (user_input or entry.data)[CONF_URL]},
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_check_same_card(self, entry: config_entries.ConfigEntry) -> None:
        await self.async_set_unique_id(card_unique_id(entry.data[CONF_CARD_NUMBER]))
        self._abort_if_unique_id_mismatch(reason="wrong_account")

    async def _async_login(
        self, url: str, card_number: str, pin: str
    ) -> tuple[str | None, dict[str, str], dict[str, str]]:
        """
        Validate the catalog and the card, turning every failure into a form error.

        Returns:
            The catalog address to store or None, the form errors, and the catalog's own message for the form.

        """
        try:
            return await validate_login(self.hass, url, card_number, pin), {}, {"catalog_message": ""}
        except ValueError:
            errors = {CONF_URL: "invalid_url"}
        except PolarisNotCatalogError:
            errors = {CONF_URL: "not_catalog"}
        except PolarisConnectionError:
            errors = {"base": "cannot_connect"}
        except PolarisAuthError as exception:
            return None, {"base": "invalid_auth"}, {"catalog_message": str(exception)}
        except PolarisError:
            errors = {"base": "unknown"}
        except Exception:  # noqa: BLE001 - Anything unexpected still has to reach the form.
            LOGGER.exception("Unexpected exception")
            errors = {"base": "unknown"}
        return None, errors, {"catalog_message": ""}

    def _other_catalog_entries(self) -> list[config_entries.ConfigEntry]:
        host = URL(self._data[CONF_URL]).host
        return [
            entry
            for entry in self._async_current_entries(include_ignore=False)
            if URL(entry.data.get(CONF_URL, "")).host != host
        ]

    async def _async_suggested_name(self) -> str:
        suffix = card_suffix(self._data[CONF_CARD_NUMBER])
        if (user_id := self.context.get("user_id")) and (user := await self.hass.auth.async_get_user(user_id)):
            if user.name:
                return f"{user.name} {suffix}"
        return f"{DEFAULT_CARD_NAME} {suffix}"

    def _rename_entry(self, entry: config_entries.ConfigEntry, title: str) -> None:
        """Rename another card and its device; entity IDs stay as they are."""
        if not title or title == entry.title:
            return
        self.hass.config_entries.async_update_entry(entry, title=title)
        device_registry = dr.async_get(self.hass)
        if device := device_registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id):
            device_registry.async_update_device(device.id, name=title)


__all__ = ["PolarisPowerpacConfigFlowHandler"]
