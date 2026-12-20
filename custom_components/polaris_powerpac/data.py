"""
Runtime data types for polaris_powerpac.

Access pattern: entry.runtime_data.client / entry.runtime_data.coordinator
"""

from dataclasses import dataclass, field
import secrets
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aiopolaris_powerpac import PolarisClient

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.loader import Integration

    from .coordinator import PolarisPowerpacDataUpdateCoordinator


type PolarisPowerpacConfigEntry = ConfigEntry[PolarisPowerpacData]


@dataclass
class PolarisPowerpacData:
    """Runtime data stored on the config entry after a successful setup."""

    client: PolarisClient
    coordinator: PolarisPowerpacDataUpdateCoordinator
    integration: Integration
    # Stands in for a login on the book covers' addresses; a new one at every setup.
    cover_token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
