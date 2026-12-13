"""Tests for adding a library card, re-login, reconfigure and the options."""

import hashlib
from typing import Any
from unittest.mock import patch

from aiopolaris_powerpac import PolarisAuthError, PolarisConnectionError, PolarisNotCatalogError, PolarisParseError
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.polaris_powerpac import async_setup_entry
from custom_components.polaris_powerpac.const import (
    CONF_BLOCK_OVERDUE_DAYS,
    CONF_CARD_NUMBER,
    CONF_DUE_SOON_DAYS,
    CONF_LIBRARY_NAME,
    CONF_PIN,
    CONF_STATUS_OVERRIDES,
    DOMAIN,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult, FlowResultType
from homeassistant.helpers import device_registry as dr

SETUP_ENTRY = "custom_components.polaris_powerpac.async_setup_entry"
CATALOG = "https://catalog.example.org/polaris/default.aspx?ctx=7.1033.0.0.1"
OTHER_CATALOG = "https://other.example.net/polaris/?ctx=3.1033.0.0.1"
CARD = "2123 4000 0055 66"


async def _start(hass: HomeAssistant, user: MockUser | None = None) -> FlowResult:
    context: dict[str, Any] = {"source": SOURCE_USER}
    if user is not None:
        context["user_id"] = user.id
    return await hass.config_entries.flow.async_init(DOMAIN, context=context)


async def _submit_card(hass: HomeAssistant, flow: FlowResult, url: str = CATALOG, card: str = CARD) -> FlowResult:
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_URL: url, CONF_CARD_NUMBER: card, CONF_PIN: "1234"}
    )


@pytest.mark.usefixtures("mock_api")
async def test_a_card_is_added_with_the_users_name(hass: HomeAssistant, hass_admin_user: MockUser) -> None:
    """The card is stored without spaces, keyed by its hash, and titled after the HA user and its last digits."""
    result = await _submit_card(hass, await _start(hass, hass_admin_user))

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "name"
    suggested = {str(key): key.description for key in result["data_schema"].schema}
    assert suggested[CONF_NAME] == {"suggested_value": f"{hass_admin_user.name} ••5566"}
    assert CONF_LIBRARY_NAME not in suggested

    with patch(SETUP_ENTRY):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "Jane ••5566"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Jane ••5566"
    assert result["data"] == {
        CONF_URL: "https://catalog.example.org/polaris/?ctx=7.1033.0.0.1",
        CONF_CARD_NUMBER: "21234000005566",
        CONF_PIN: "1234",
    }
    assert result["result"].unique_id == hashlib.sha256(b"21234000005566").hexdigest()


@pytest.mark.usefixtures("mock_api")
async def test_the_first_form_links_the_documentation(hass: HomeAssistant) -> None:
    """Every placeholder in the form's description is filled."""
    result = await _start(hass)

    assert result["description_placeholders"]["documentation_url"].startswith("https://github.com/")


@pytest.mark.usefixtures("mock_api")
async def test_without_a_user_the_title_falls_back(hass: HomeAssistant) -> None:
    """A flow started without a user still gets a sensible title."""
    result = await _submit_card(hass, await _start(hass))

    suggested = {str(key): key.description for key in result["data_schema"].schema}
    assert suggested[CONF_NAME] == {"suggested_value": "Library card ••5566"}


@pytest.mark.parametrize(
    ("setting", "error", "errors"),
    [
        ("catalog_error", ValueError("bad"), {CONF_URL: "invalid_url"}),
        ("catalog_error", PolarisNotCatalogError("no"), {CONF_URL: "not_catalog"}),
        ("catalog_error", PolarisConnectionError("down"), {"base": "cannot_connect"}),
        ("login_error", PolarisAuthError("Login attempt 1 of 5"), {"base": "invalid_auth"}),
        ("login_error", PolarisParseError("layout"), {"base": "unknown"}),
        ("login_error", RuntimeError("bug"), {"base": "unknown"}),
    ],
)
async def test_failures_reach_the_form(
    hass: HomeAssistant,
    mock_api: Any,
    setting: str,
    error: Exception,
    errors: dict[str, str],
) -> None:
    """Each failure is shown on the form; nothing is retried on the user's behalf."""
    setattr(mock_api, setting, error)

    result = await _submit_card(hass, await _start(hass))

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == errors
    assert mock_api.logins <= 1


async def test_the_catalogs_login_message_is_shown(hass: HomeAssistant, mock_api: Any) -> None:
    """The catalog says how many attempts are left; the form passes that on."""
    mock_api.login_error = PolarisAuthError("Login attempt 2 of 5")

    result = await _submit_card(hass, await _start(hass))

    assert result["description_placeholders"]["catalog_message"] == "Login attempt 2 of 5"


async def test_a_malformed_address_never_logs_in(hass: HomeAssistant, mock_api: Any) -> None:
    """A typo in the address is caught before the card is tried."""
    result = await _submit_card(hass, await _start(hass), url="https:/catalog")

    assert result["errors"] == {CONF_URL: "invalid_url"}
    assert mock_api.logins == 0


async def test_the_same_card_cannot_be_added_twice(
    hass: HomeAssistant,
    mock_api: Any,
    config_entry: MockConfigEntry,
) -> None:
    """The card number decides; spaces do not make it a new card, and no login is attempted."""
    config_entry.add_to_hass(hass)

    result = await _submit_card(hass, await _start(hass), card="2123 4000 0012 34")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert mock_api.logins == 0


async def test_a_second_catalog_asks_for_library_names(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """A card from another catalog gets the library's name, and the existing card may get its own."""
    result = await _submit_card(hass, await _start(hass), url=OTHER_CATALOG)
    assert {str(key) for key in result["data_schema"].schema} == {CONF_NAME, CONF_LIBRARY_NAME}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Jane ••5566", CONF_LIBRARY_NAME: "Other Library"}
    )
    assert result["step_id"] == "rename"
    assert result["description_placeholders"] == {"name": "Jane ••1234", "catalog": "catalog.example.org"}

    with patch(SETUP_ENTRY):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_NAME: "Jane ••1234 Example Library"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Jane ••5566 Other Library"
    assert init_integration.title == "Jane ••1234 Example Library"
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, init_integration.entry_id), init_integration.entry_id
    )
    assert device is not None
    assert device.name == "Jane ••1234 Example Library"


async def test_a_second_card_from_the_same_catalog_needs_no_library_name(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Cards from one catalog are told apart by their names alone."""
    result = await _submit_card(hass, await _start(hass))
    assert {str(key) for key in result["data_schema"].schema} == {CONF_NAME}

    with patch(SETUP_ENTRY):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: "Sam ••5566"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert init_integration.title == "Jane ••1234"


async def test_reauth_takes_a_new_pin_and_reloads_once(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """Only the PIN is asked again; the flow's own reload is the only one."""
    with patch(SETUP_ENTRY, wraps=async_setup_entry) as setup_entry:
        result = await init_integration.start_reauth_flow(hass)
        assert result["description_placeholders"]["name"] == "Jane ••1234"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PIN: "9999"})
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert init_integration.data[CONF_PIN] == "9999"
    assert setup_entry.call_count == 1


async def test_reauth_with_a_wrong_pin_stays_on_the_form(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    mock_api: Any,
) -> None:
    """A refused PIN is not stored."""
    mock_api.login_error = PolarisAuthError("Login attempt 1 of 5")

    result = await init_integration.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PIN: "9999"})

    assert result["errors"] == {"base": "invalid_auth"}
    assert init_integration.data[CONF_PIN] == "0000"


async def test_reconfigure_changes_the_address_with_the_stored_pin(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    mock_api: Any,
) -> None:
    """The catalog address changes for the same card, through one reload; the PIN is not asked."""
    with patch(SETUP_ENTRY, wraps=async_setup_entry) as setup_entry:
        result = await init_integration.start_reconfigure_flow(hass)
        suggested = {str(key): key.description for key in result["data_schema"].schema}
        assert suggested[CONF_URL] == {"suggested_value": init_integration.data[CONF_URL]}
        assert set(suggested) == {CONF_URL}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: "https://new.example.org/polaris/?ctx=7.1033.0.0.1"}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert init_integration.data[CONF_URL] == "https://new.example.org/polaris/?ctx=7.1033.0.0.1"
    assert init_integration.data[CONF_PIN] == "0000"
    assert mock_api.logins == 1
    assert setup_entry.call_count == 1


async def test_options_are_parsed_and_reload_once(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
) -> None:
    """Status label meanings are stored as a mapping, and the change takes effect through one reload."""
    with patch(SETUP_ENTRY, wraps=async_setup_entry) as setup_entry:
        result = await hass.config_entries.options.async_init(init_integration.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_STATUS_OVERRIDES: "Active=copy_found, Shipped = IN_TRANSIT, Paused=pending",
                CONF_DUE_SOON_DAYS: 3,
                CONF_BLOCK_OVERDUE_DAYS: 30,
            },
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert init_integration.options == {
        CONF_STATUS_OVERRIDES: {"Active": "pending", "Shipped": "in_transit", "Paused": "pending"},
        CONF_DUE_SOON_DAYS: 3,
        CONF_BLOCK_OVERDUE_DAYS: 30,
    }
    assert setup_entry.call_count == 1

    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    defaults = {str(key): key.default() for key in result["data_schema"].schema}
    assert defaults[CONF_STATUS_OVERRIDES] == "Active=copy_found, Shipped=in_transit, Paused=copy_found"


@pytest.mark.parametrize("text", ["Active", "Active=sleeping", "=pending"])
async def test_unknown_status_meanings_are_refused(
    init_integration: MockConfigEntry,
    hass: HomeAssistant,
    text: str,
) -> None:
    """Only the library's own statuses can be assigned to a label."""
    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_STATUS_OVERRIDES: text, CONF_DUE_SOON_DAYS: 2}
    )

    assert result["errors"] == {CONF_STATUS_OVERRIDES: "invalid_status_overrides"}
    assert result["description_placeholders"]["pair"] == text
