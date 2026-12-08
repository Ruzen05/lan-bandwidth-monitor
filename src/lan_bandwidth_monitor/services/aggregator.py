"""Per-device bandwidth attribution, Mbps computation, spike detection, & SVG bars."""

from __future__ import annotations

import html
import ipaddress
from collections import Counter, defaultdict

from lan_bandwidth_monitor.config import BandwidthConfig
from lan_bandwidth_monitor.models import BandwidthSnapshot, DeviceBandwidth, TrafficFlow
from lan_bandwidth_monitor.services.collector import port_to_service
from lan_bandwidth_monitor.services.storage import BandwidthStorage


def _bytes_to_mbps(byte_count: int, window_seconds: float) -> float:
    if window_seconds <= 0:
        return 0.0
    return round((byte_count * 8.0) / (window_seconds * 1_000_000.0), 3)


class BandwidthAggregator:
    """Attributes TrafficFlow packets to LAN hosts and flags bandwidth spikes."""

    def __init__(self, config: BandwidthConfig | None = None) -> None:
        self.config = config or BandwidthConfig.from_env()
        self.network = ipaddress.ip_network(self.config.lan_cidr, strict=False)
        self.storage = BandwidthStorage(self.config.db_path)

    def _is_lan(self, ip_str: str) -> bool:
        try:
            return ipaddress.ip_address(ip_str) in self.network
        except ValueError:
            return False

    def aggregate(
        self,
        flows: list[TrafficFlow],
        window_seconds: float = 10.0,
        persist: bool = True,
    ) -> BandwidthSnapshot:
        """Compute per-device upload/download rates and protocol share over `window_seconds`."""
        aliases = self.storage.get_aliases()
        dl_bytes: dict[str, int] = defaultdict(int)
        ul_bytes: dict[str, int] = defaultdict(int)
        protos: dict[str, Counter[str]] = defaultdict(Counter)
        services: dict[str, Counter[str]] = defaultdict(Counter)

        for flow in flows:
            src_lan = self._is_lan(flow.src_ip)
            dst_lan = self._is_lan(flow.dst_ip)
            if not src_lan and not dst_lan:
                continue

            if src_lan:
                ul_bytes[flow.src_ip] += flow.bytes_count
                protos[flow.src_ip][flow.protocol] += flow.bytes_count
                services[flow.src_ip][port_to_service(flow.dst_port, flow.protocol)] += (
                    flow.bytes_count
                )
            if dst_lan:
                dl_bytes[flow.dst_ip] += flow.bytes_count
                protos[flow.dst_ip][flow.protocol] += flow.bytes_count
                services[flow.dst_ip][port_to_service(flow.src_port, flow.protocol)] += (
                    flow.bytes_count
                )

        all_ips = set(dl_bytes.keys()) | set(ul_bytes.keys())
        grand_total = sum(dl_bytes[ip] + ul_bytes[ip] for ip in all_ips)

        devices: list[DeviceBandwidth] = []
        spikes: list[str] = []

        for ip in all_ips:
            dl = dl_bytes[ip]
            ul = ul_bytes[ip]
            tot = dl + ul
            dl_mbps = _bytes_to_mbps(dl, window_seconds)
            ul_mbps = _bytes_to_mbps(ul, window_seconds)
            tot_mbps = round(dl_mbps + ul_mbps, 3)
            share = round((tot / grand_total) * 100.0, 2) if grand_total > 0 else 0.0
            alias = aliases.get(ip, "")
            top_svcs = [svc for svc, _ in services[ip].most_common(3)]

            dev = DeviceBandwidth(
                ip=ip,
                alias=alias,
                download_bytes=dl,
                upload_bytes=ul,
                total_bytes=tot,
                download_mbps=dl_mbps,
                upload_mbps=ul_mbps,
                total_mbps=tot_mbps,
                share_pct=share,
                protocols=dict(protos[ip]),
                top_services=top_svcs,
            )
            devices.append(dev)
            if tot_mbps >= self.config.spike_threshold_mbps:
                label = f"{alias} ({ip})" if alias else ip
                spikes.append(
                    f"Bandwidth spike on {label}: {tot_mbps:.2f} Mbps "
                    f"(threshold {self.config.spike_threshold_mbps:.1f} Mbps)"
                )

        devices.sort(key=lambda d: d.total_bytes, reverse=True)
        if persist and devices:
            self.storage.add_usage(devices)

        return BandwidthSnapshot(
            window_seconds=window_seconds,
            total_bytes=grand_total,
            total_mbps=_bytes_to_mbps(grand_total, window_seconds),
            devices=devices,
            spike_alerts=spikes,
        )


def render_usage_svg(snapshot: BandwidthSnapshot) -> str:
    """Render an inline SVG horizontal stacked download/upload bar chart per device."""
    width = 720
    row_h = 36
    pad_t = 28
    height = pad_t + max(len(snapshot.devices), 1) * row_h + 16
    max_bytes = max((d.total_bytes for d in snapshot.devices), default=1) or 1
    bar_max_w = 390

    rows: list[str] = []
    for idx, d in enumerate(snapshot.devices):
        y = pad_t + idx * row_h
        label = html.escape(d.alias or d.ip)
        dl_w = (d.download_bytes / max_bytes) * bar_max_w
        ul_w = (d.upload_bytes / max_bytes) * bar_max_w
        rows.append(
            f'<text x="12" y="{y + 16}" font-size="12" fill="#e2e8f0">{label}</text>'
            f'<rect x="195" y="{y + 4}" width="{dl_w:.1f}" height="16" rx="3" fill="#38bdf8" />'
            f'<rect x="{195 + dl_w:.1f}" y="{y + 4}" width="{ul_w:.1f}" height="16" '
            f'rx="3" fill="#f59e0b" />'
            f'<text x="{202 + dl_w + ul_w:.1f}" y="{y + 16}" font-size="11" '
            f'fill="#94a3b8">{d.total_mbps:.2f} Mbps ({d.share_pct}%)</text>'
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" '
        f'style="background:#020617;border-radius:8px;border:1px solid #1e293b">'
        '<text x="12" y="18" font-size="13" font-weight="600" fill="#f8fafc">'
        "Per-Device Throughput (Blue=Download, Amber=Upload)</text>" + "".join(rows) + "</svg>"
    )
