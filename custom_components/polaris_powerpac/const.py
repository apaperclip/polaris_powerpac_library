"""Constants for polaris_powerpac."""

from logging import Logger, getLogger
from typing import Final

LOGGER: Logger = getLogger(__package__)

DOMAIN: Final = "polaris_powerpac"

CONF_CARD_NUMBER: Final = "card_number"
CONF_PIN: Final = "pin"
CONF_LIBRARY_NAME: Final = "library_name"
CONF_STATUS_OVERRIDES: Final = "status_overrides"
CONF_DUE_SOON_DAYS: Final = "due_soon_days"
DEFAULT_DUE_SOON_DAYS: Final = 2
CONF_BLOCK_OVERDUE_DAYS: Final = "block_overdue_days"

# The first successful check of a day reads everything; the later ones only the requests page.
CHECK_HOURS: Final = (8, 12, 16)
# Dates, day counts and estimates count from today, so the data is rebuilt just after midnight.
REBUILD_HOUR: Final = 0
REBUILD_MINUTE: Final = 1

STORAGE_VERSION: Final = 1
STORAGE_MINOR_VERSION: Final = 1

# The unique ID suffix of a book's status sensor: `{entry_id}_{journey_id}_status`.
BOOK_KEY_SUFFIX: Final = "_status"
