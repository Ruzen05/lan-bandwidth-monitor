"""Configuration settings for LAN Bandwidth Monitor."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class BandwidthConfig(BaseModel):
    """Runtime settings for LAN CIDR boundary, SQLite DB, and spike threshold."""

    db_path: Path = Field(default_factory=lambda: Path("data/bandwidth.db"))
    lan_cidr: str = "192.168.1.0/24"
    spike_threshold_mbps: float = Field(default=50.0, gt=0.0)

    @classmethod
    def from_env(cls) -> BandwidthConfig:
        """Load configuration from environment variables."""
        return cls(
            db_path=Path(os.getenv("BW_DB_PATH", "data/bandwidth.db")),
            lan_cidr=os.getenv("BW_LAN_CIDR", "192.168.1.0/24"),
            spike_threshold_mbps=float(os.getenv("BW_SPIKE_THRESHOLD_MBPS", "50.0")),
        )
