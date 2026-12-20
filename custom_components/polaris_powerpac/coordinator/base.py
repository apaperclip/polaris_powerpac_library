"""Data update coordinator for polaris_powerpac: scheduled checks against the stored tracker."""

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from aiopolaris_powerpac import PolarisAuthError, PolarisError, PolarisParseError

from custom_components.polaris_powerpac.const import (
    CHECK_HOURS,
    CONF_DUE_SOON_DAYS,
    DEFAULT_DUE_SOON_DAYS,
    DOMAIN,
    LOGGER,
    REBUILD_HOUR,
    REBUILD_MINUTE,
)
from custom_components.polaris_powerpac.tracking import CheckScope, Tracker, estimate_accuracy, run_check, summary
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .data import LibraryData

# Repairs: what the user can act on. Issue IDs end in the entry ID, one issue per card.
ISSUE_MISSING_LIBRARY_CODE = "missing_library_code"
ISSUE_CATALOG_CHANGED = "catalog_changed"
ISSUE_CHECKS_FAILING = "checks_failing"
# A page the library cannot read this many checks in a row points at a changed catalog, not a hiccup.
PARSE_ERRORS_FOR_ISSUE = 3
FAILING_FOR_ISSUE = timedelta(days=1)

if TYPE_CHECKING:
    from aiopolaris_powerpac import PolarisClient

    from custom_components.polaris_powerpac.data import PolarisPowerpacConfigEntry
    from custom_components.polaris_powerpac.tracking import CheckResult
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.storage import Store


class PolarisPowerpacDataUpdateCoordinator(DataUpdateCoordinator[LibraryData]):
    """
    Run the day's catalog checks and hand every entity the same view of the stored tracker.

    Checks run at fixed times rather than on an interval. A failed check keeps serving the stored
    history, which is still true; only an entry that never had a successful check fails setup.
    """

    config_entry: PolarisPowerpacConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: PolarisPowerpacConfigEntry,
        client: PolarisClient,
        store: Store[dict[str, Any]],
    ) -> None:
        """Set up the coordinator for one library card."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=None,
        )
        self.client = client
        self.store = store
        self.tracker = self._new_tracker(None)
        self.last_success: datetime | None = None
        self.last_full_check: datetime | None = None
        self.last_scope: CheckScope | None = None
        self.last_error: str | None = None
        self.failing_since: datetime | None = None
        # When the catalog was last asked, whether or not it answered; the refresh action's rate limit reads it.
        self.last_check_attempt: datetime | None = None
        self.last_warnings: list[str] = []
        self._parse_errors = 0
        self._startup = True

    def _new_tracker(self, data: dict[str, Any] | None) -> Tracker:
        due_soon_days = self.config_entry.options.get(CONF_DUE_SOON_DAYS, DEFAULT_DUE_SOON_DAYS)
        return Tracker.from_dict(data, due_soon_days=due_soon_days)

    async def async_load(self) -> None:
        """Restore the tracker and the check history saved by earlier runs."""
        stored = await self.store.async_load() or {}
        self.tracker = self._new_tracker(stored.get("tracker"))
        self.last_success = _parse_datetime(stored.get("last_success"))
        self.last_full_check = _parse_datetime(stored.get("last_full_check"))

    @callback
    def async_schedule(self) -> list[CALLBACK_TYPE]:
        """
        Start the daily check and rebuild timers.

        Returns:
            The callbacks that stop them, for the entry to call on unload.

        """
        return [
            async_track_time_change(self.hass, self._async_scheduled_check, hour=CHECK_HOURS, minute=0, second=0),
            async_track_time_change(self.hass, self._async_rebuild, hour=REBUILD_HOUR, minute=REBUILD_MINUTE, second=0),
        ]

    async def _async_scheduled_check(self, _now: datetime) -> None:
        if self.config_entry.pref_disable_polling:
            return
        await self.async_refresh()

    @callback
    def _async_rebuild(self, _now: datetime) -> None:
        self.async_set_updated_data(self._build(dt_util.now().date()))

    def scope_for(self, today: date) -> CheckScope:
        """
        Return what a check made now would read.

        Returns:
            FULL until a full check succeeded today, REQUESTS afterwards.

        """
        if self.tracker.last_loans_update != today:
            return CheckScope.FULL
        return CheckScope.REQUESTS

    async def _async_update_data(self) -> LibraryData:
        """
        Check the catalog if one is due, then build the entities' view of the tracker.

        Returns:
            The view of the stored tracker for today.

        Raises:
            ConfigEntryAuthFailed: If the catalog refused the card or PIN; triggers reauth.
            UpdateFailed: If the check failed and no earlier check ever succeeded.

        """
        today = dt_util.now().date()
        scope = self.scope_for(today)
        startup, self._startup = self._startup, False

        if startup and scope is CheckScope.REQUESTS:
            # Today's full check already ran before this restart; the stored data is current enough.
            return self._build(today)
        if scope is CheckScope.REQUESTS and not self.tracker.open_requests:
            return self._build(today)

        self.last_check_attempt = dt_util.utcnow()
        try:
            result = await run_check(self.client, self.tracker, today, scope=scope)
        except PolarisAuthError as exception:
            await self.client.logout()
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from exception
        except PolarisError as exception:
            await self.client.logout()
            return self._failed(today, exception)

        # Ending the session lets the next check log in straight away instead of being bounced to the login page,
        # and leaves no session open on the library's server between checks.
        await self.client.logout()
        await self._async_succeeded(result)
        return self._build(today)

    def _failed(self, today: date, exception: PolarisError) -> LibraryData:
        self._parse_errors = self._parse_errors + 1 if isinstance(exception, PolarisParseError) else 0
        if self._parse_errors >= PARSE_ERRORS_FOR_ISSUE:
            self._create_issue(ISSUE_CATALOG_CHANGED, ir.IssueSeverity.ERROR)
        if self.last_success is None:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
            ) from exception
        now = dt_util.utcnow()
        if self.failing_since is None:
            self.failing_since = now
            LOGGER.info("Library check failed, keeping the data of the last successful check: %s", exception)
        self.last_error = str(exception)
        if now - self.failing_since >= FAILING_FOR_ISSUE:
            self._create_issue(ISSUE_CHECKS_FAILING, ir.IssueSeverity.WARNING)
        return self._build(today)

    async def _async_succeeded(self, result: CheckResult) -> None:
        now = dt_util.utcnow()
        self.last_success = now
        self.last_scope = result.scope
        if result.scope is CheckScope.FULL:
            self.last_full_check = now
        self.last_error = None
        self.failing_since = None
        self.last_warnings = list(result.warnings)
        self._parse_errors = 0
        self._delete_issue(ISSUE_CATALOG_CHANGED)
        self._delete_issue(ISSUE_CHECKS_FAILING)
        await self.store.async_save(self._stored())
        for event in result.events:
            self.hass.bus.async_fire(
                f"{DOMAIN}_{event.type.value}",
                {
                    "config_entry_id": self.config_entry.entry_id,
                    "record_id": event.record_id,
                    "title": event.title,
                    "on": event.on.isoformat(),
                    **event.data,
                },
            )

    @callback
    def async_check_library_code(self) -> None:
        """Raise a repair issue while the catalog address lacks the library code, without which requests go unseen."""
        if self.client.ctx:
            self._delete_issue(ISSUE_MISSING_LIBRARY_CODE)
        else:
            self._create_issue(ISSUE_MISSING_LIBRARY_CODE, ir.IssueSeverity.WARNING)

    def _issue_id(self, issue: str) -> str:
        return f"{issue}_{self.config_entry.entry_id}"

    def _create_issue(self, issue: str, severity: ir.IssueSeverity) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id(issue),
            is_fixable=False,
            severity=severity,
            translation_key=issue,
            translation_placeholders={"name": self.config_entry.title},
        )

    def _delete_issue(self, issue: str) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(issue))

    def _stored(self) -> dict[str, Any]:
        return {
            "tracker": self.tracker.to_dict(),
            "last_success": _format_datetime(self.last_success),
            "last_full_check": _format_datetime(self.last_full_check),
        }

    def _build(self, today: date) -> LibraryData:
        return LibraryData(
            today=today,
            journeys=tuple(self.tracker.journeys(today)),
            checked_out=tuple(self.tracker.checked_out(today)),
            requested=tuple(self.tracker.requested(today)),
            recently_finished=tuple(self.tracker.recently_finished(today)),
            metrics=summary(self.tracker, today),
            accuracy=estimate_accuracy(self.tracker, today),
            last_success=self.last_success,
            last_full_check=self.last_full_check,
            last_scope=self.last_scope,
            last_error=self.last_error,
            failing_since=self.failing_since,
        )


@callback
def async_delete_issues(hass: HomeAssistant, entry_id: str) -> None:
    """Remove every repair issue of a card, when the card itself is removed."""
    for issue in (ISSUE_MISSING_LIBRARY_CODE, ISSUE_CATALOG_CHANGED, ISSUE_CHECKS_FAILING):
        ir.async_delete_issue(hass, DOMAIN, f"{issue}_{entry_id}")


def _parse_datetime(value: Any) -> datetime | None:
    return dt_util.parse_datetime(value) if isinstance(value, str) else None


def _format_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
