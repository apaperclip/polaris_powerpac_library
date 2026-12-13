"""Normalisation of what the user types: card numbers and status label overrides."""

import hashlib

from aiopolaris_powerpac import HoldStatus


def normalize_card_number(card_number: str) -> str:
    """
    Remove the spaces people type into a card number.

    Returns:
        The card number without whitespace.

    """
    return "".join(card_number.split())


def card_unique_id(card_number: str) -> str:
    """
    Build the config entry's unique ID from a card number.

    The card number is the only identifier that belongs to the card; it is hashed so the number itself is not
    stored a second time. Source: docs/development/decisions/20261212-unique-id-hashed-card-number.md

    Returns:
        The SHA-256 hex digest of the normalised card number.

    """
    return hashlib.sha256(normalize_card_number(card_number).encode()).hexdigest()


def card_suffix(card_number: str) -> str:
    """
    Return the short form of a card number used in entry titles.

    Returns:
        "••" and the last four digits.

    """
    return f"••{normalize_card_number(card_number)[-4:]}"


# The names the integration shows, accepted in the options next to the standard Polaris names they stand for.
FRIENDLY_STATUSES: dict[str, HoldStatus] = {
    "waiting": HoldStatus.ACTIVE,
    "copy_found": HoldStatus.PENDING,
    "in_transit": HoldStatus.IN_TRANSIT,
    "ready": HoldStatus.READY,
    "suspended": HoldStatus.INACTIVE,
    "not_picked_up": HoldStatus.UNCLAIMED,
    "not_supplied": HoldStatus.NOT_SUPPLIED,
    "expired": HoldStatus.EXPIRED,
    "cancelled": HoldStatus.CANCELLED,
}
_FRIENDLY_NAME = {status.value: name for name, status in FRIENDLY_STATUSES.items()}


def parse_status_overrides(text: str) -> dict[str, str]:
    """
    Parse "Label=status, Label=status" into the overrides the library takes.

    A status is one of the names the integration shows (`copy_found`) or a standard Polaris name (`pending`).

    Returns:
        Catalog label to `HoldStatus` value.

    Raises:
        ValueError: If a pair is malformed or names an unknown status.

    """
    known = {status.value for status in HoldStatus if status is not HoldStatus.UNKNOWN}
    overrides: dict[str, str] = {}
    for pair in text.replace("\n", ",").split(","):
        if not pair.strip():
            continue
        label, separator, status = pair.partition("=")
        label, status = label.strip(), status.strip().lower().replace(" ", "_")
        if status in FRIENDLY_STATUSES:
            status = FRIENDLY_STATUSES[status].value
        if not separator or not label or status not in known:
            raise ValueError(pair.strip())
        overrides[label] = status
    return overrides


def format_status_overrides(overrides: dict[str, str] | None) -> str:
    """
    Write overrides back in the form the options field shows, with the names the integration shows.

    Returns:
        "Label=status" pairs separated by commas.

    """
    return ", ".join(f"{label}={_FRIENDLY_NAME.get(status, status)}" for label, status in (overrides or {}).items())


__all__ = [
    "FRIENDLY_STATUSES",
    "card_suffix",
    "card_unique_id",
    "format_status_overrides",
    "normalize_card_number",
    "parse_status_overrides",
]
