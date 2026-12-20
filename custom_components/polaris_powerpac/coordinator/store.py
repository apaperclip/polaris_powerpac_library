"""The `Store` holding a card's history: the tracker and when the catalog was last checked."""

from typing import Any

from homeassistant.helpers.storage import Store


class PolarisPowerpacStore(Store[dict[str, Any]]):
    """
    One card's stored history, `{"tracker": Tracker.to_dict(), "last_success": …, "last_full_check": …}`.

    A change to that structure, or to the tracker's own, raises `STORAGE_VERSION` or `STORAGE_MINOR_VERSION` and adds
    its step to `_async_migrate_func`, behind the stored-data compatibility test.
    """

    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Bring data saved by an older version up to the current format.

        Returns:
            The data in the current format.

        Raises:
            NotImplementedError: For a major version this code has no migration for.

        """
        if old_major_version == 1:
            # 1.2 adds an optional cover_url to loans and requests and an optional estimates log to requests, so 1.1
            # data loads as it is; a newer minor version keeps its data, as Home Assistant expects.
            return old_data
        raise NotImplementedError
