"""Pydantic models for packet flows, device bandwidth summaries, and alerts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class TrafficFlow(BaseModel):
    """Single observed network packet or flow slice."""

    src_ip: str
    dst_ip: str
    protocol: Literal["TCP", "UDP", "ICMP", "OTHER"] = "TCP"
    src_port: int = 0
    dst_port: int = 0
    bytes_count: int = Field(ge=0)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class DeviceBandwidth(BaseModel):
    """Aggregated upload/download consumption and throughput for a single LAN IP."""

    ip: str
    alias: str = ""
    download_bytes: int = 0
    upload_bytes: int = 0
    total_bytes: int = 0
    download_mbps: float = 0.0
    upload_mbps: float = 0.0
    total_mbps: float = 0.0
    share_pct: float = 0.0
    protocols: dict[str, int] = Field(default_factory=dict)
    top_services: list[str] = Field(default_factory=list)


class BandwidthSnapshot(BaseModel):
    """Network-wide per-device bandwidth report over a measurement interval."""

    window_seconds: float
    total_bytes: int
    total_mbps: float
    devices: list[DeviceBandwidth]
    spike_alerts: list[str] = Field(default_factory=list)
