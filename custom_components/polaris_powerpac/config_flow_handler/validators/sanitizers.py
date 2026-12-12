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


def parse_status_overrides(text: str) -> dict[str, str]:
    """
    Parse "Label=status, Label=status" into the overrides the library takes.

    Returns:
        Catalog label to `HoldStatus` value.

    Raises:
        ValueError: If a pair is malformed or names an unknown status.

    """
    known = {status.value for status in HoldStatus}
    overrides: dict[str, str] = {}
    for pair in text.replace("\n", ",").split(","):
        if not pair.strip():
            continue
        label, separator, status = pair.partition("=")
        label, status = label.strip(), status.strip().lower()
        if not separator or not label or status not in known:
            raise ValueError(pair.strip())
        overrides[label] = status
    return overrides


def format_status_overrides(overrides: dict[str, str] | None) -> str:
    """
    Write overrides back in the form the options field shows.

    Returns:
        "Label=status" pairs separated by commas.

    """
    return ", ".join(f"{label}={status}" for label, status in (overrides or {}).items())


__all__ = [
    "card_suffix",
    "card_unique_id",
    "format_status_overrides",
    "normalize_card_number",
    "parse_status_overrides",
]
