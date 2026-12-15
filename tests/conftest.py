"""Shared fixtures for the polaris_powerpac tests."""

from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import date, timedelta
import hashlib
import logging
from typing import Any
from unittest.mock import patch

from aiopolaris_powerpac import Account, Checkout, Hold, HoldStatus, PolarisError, normalize_catalog_url
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.polaris_powerpac.const import CONF_CARD_NUMBER, CONF_PIN, DOMAIN
from custom_components.polaris_powerpac.tracking import CheckResult, CheckScope, Tracker
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

CARD_NUMBER = "21234000001234"
CATALOG_URL = "https://catalog.example.org/polaris/default.aspx?ctx=7.1033.0.0.1"
ENTRY_TITLE = "Jane ••1234"


class FakeClient:
    """The part of `PolarisClient` the config flow uses, answering for a `FakeCatalog`."""

    def __init__(self, catalog: FakeCatalog, url: str) -> None:
        """Remember the catalog it answers for and the address it was given."""
        self._catalog = catalog
        self._url = url
        self.ctx: str | None = None

    async def verify_catalog(self) -> str:
        """
        Find the catalog behind the address, as the library does.

        Returns:
            The catalog's base URL.

        Raises:
            PolarisError: The error the test set for the catalog.

        """
        if self._catalog.catalog_error is not None:
            raise self._catalog.catalog_error
        base_url, self.ctx = normalize_catalog_url(self._url)
        return str(base_url)

    async def login(self) -> None:
        """
        Log in with the card.

        Raises:
            PolarisError: The error the test set for the login.

        """
        self._catalog.logins += 1
        if self._catalog.login_error is not None:
            raise self._catalog.login_error


@dataclass
class FakeCatalog:
    """Stands in for the catalog: the account `run_check` reads, and the errors it or the login raise."""

    account: Account = field(default_factory=lambda: FakeCatalog.default_account())
    error: PolarisError | None = None
    catalog_error: Exception | None = None
    login_error: Exception | None = None
    scopes: list[CheckScope] = field(default_factory=list)
    logins: int = 0

    @staticmethod
    def default_account() -> Account:
        """
        Build the account a card starts with: one book due in eight days and one request waiting in line.

        Returns:
            The account.

        """
        return Account(
            checkouts=[FakeCatalog.loan(1, dt_util.now().date() + timedelta(days=8))],
            holds=[FakeCatalog.request(1)],
        )

    def client(self, url: str, *_: Any, **__: Any) -> FakeClient:
        """
        Stand in for the `PolarisClient` constructor.

        Returns:
            A client answering for this catalog.

        """
        return FakeClient(self, url)

    @staticmethod
    def loan(number: int, due: date, title: str | None = None) -> Checkout:
        """
        Build a checked-out book as the catalog's Items Out page lists it.

        Returns:
            The checkout.

        """
        return Checkout(
            title=title or f"Book {number}",
            due_date=due,
            item_id=str(100 + number),
            bib_id=str(500 + number),
            renewals_left=2,
            can_renew=True,
            raw={},
        )

    @staticmethod
    def request(number: int, status: HoldStatus = HoldStatus.ACTIVE, *, position: int | None = 3) -> Hold:
        """
        Build a request as the catalog's Requests page lists it.

        Returns:
            The request.

        """
        return Hold(
            title=f"Request {number}",
            status=status,
            status_text=status.value,
            hold_id=str(200 + number),
            bib_id=str(600 + number),
            queue_position=position,
            queue_length=9 if position else None,
            raw={},
        )

    async def run_check(
        self,
        client: Any,
        tracker: Tracker,
        today: date,
        *,
        scope: CheckScope | str = CheckScope.FULL,
        **_: Any,
    ) -> CheckResult:
        """
        Apply the account to the tracker the way the library's `run_check` does.

        Returns:
            The check's result.

        Raises:
            PolarisError: The error the test set.

        """
        scope = CheckScope(scope)
        self.scopes.append(scope)
        if self.error is not None:
            raise self.error
        if scope is CheckScope.REQUESTS and tracker.requests_gone(self.account.holds):
            scope = CheckScope.FULL
        full = scope is CheckScope.FULL
        account = Account(checkouts=self.account.checkouts if full else [], holds=self.account.holds)
        events = tracker.update(account, today, include_loans=full)
        return CheckResult(
            account=account,
            events=events,
            titles={},
            details_fetched=0,
            details_pending=0,
            warnings=[],
            scope=scope,
        )


@pytest.fixture(autouse=True)
def fail_on_deprecation_report(caplog: pytest.LogCaptureFixture) -> Generator[None]:
    """Fail a test when Home Assistant logs a deprecation this integration caused."""
    yield
    reports = [
        message
        for record in [*caplog.get_records("setup"), *caplog.get_records("call")]
        if record.levelno >= logging.WARNING
        and DOMAIN in (message := record.getMessage())
        and message.startswith(("Detected that custom integration", "The deprecated"))
    ]
    assert not reports, "\n".join(reports)


@pytest.fixture
def mock_api() -> Generator[FakeCatalog]:
    """Replace the library where the integration uses it — the check and the config flow's login — with a fake."""
    fake = FakeCatalog()
    with (
        patch("custom_components.polaris_powerpac.coordinator.base.run_check", side_effect=fake.run_check),
        patch(
            "custom_components.polaris_powerpac.config_flow_handler.validators.credentials.PolarisClient",
            side_effect=fake.client,
        ),
    ):
        yield fake


@pytest.fixture
def config_entry(request: pytest.FixtureRequest) -> MockConfigEntry:
    """Return a config entry for one library card; parametrize it indirectly to set its options."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=ENTRY_TITLE,
        unique_id=hashlib.sha256(CARD_NUMBER.encode()).hexdigest(),
        data={CONF_URL: CATALOG_URL, CONF_CARD_NUMBER: CARD_NUMBER, CONF_PIN: "0000"},
        options=getattr(request, "param", {}),
    )


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_api: FakeCatalog,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """
    Set up the integration from a config entry.

    Returns:
        The config entry, now loaded.

    """
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
