"""FastAPI bandwidth monitoring dashboard and JSON API."""

from __future__ import annotations

import html

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from lan_bandwidth_monitor.config import BandwidthConfig
from lan_bandwidth_monitor.models import TrafficFlow
from lan_bandwidth_monitor.services.aggregator import BandwidthAggregator, render_usage_svg
from lan_bandwidth_monitor.services.collector import (
    generate_sample_flows,
    read_host_nic_counters,
)


class AliasPayload(BaseModel):
    """Friendly device label assignment."""

    ip: str
    alias: str


class FlowsPayload(BaseModel):
    """Submitted packet/flow slice for attribution."""

    window_seconds: float = 10.0
    flows: list[TrafficFlow]


def create_web_app(config: BandwidthConfig | None = None) -> FastAPI:
    """Create the FastAPI LAN bandwidth monitoring dashboard."""
    cfg = config or BandwidthConfig.from_env()
    agg = BandwidthAggregator(config=cfg)
    app = FastAPI(title="LAN Bandwidth Monitor", version="0.1.0")
    app.state.aggregator = agg

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> str:
        snap = agg.aggregate(generate_sample_flows(), window_seconds=10.0, persist=False)
        svg = render_usage_svg(snap)
        rows = "".join(
            f"<tr><td>{html.escape(d.ip)}</td>"
            f"<td>{html.escape(d.alias or '-')}</td>"
            f"<td>{d.download_mbps:.2f} Mbps</td>"
            f"<td>{d.upload_mbps:.2f} Mbps</td>"
            f"<td>{d.share_pct:.1f}%</td>"
            f"<td>{html.escape(', '.join(d.top_services))}</td></tr>"
            for d in snap.devices
        )
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>LAN Bandwidth Monitor</title>"
            "<style>body{font-family:system-ui,sans-serif;max-width:1000px;margin:2rem auto;"
            "padding:0 1rem;background:#0f172a;color:#e2e8f0}table{width:100%;"
            "border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #334155;"
            "padding:.55rem;text-align:left}th{background:#1e293b}</style></head><body>"
            "<h1>Per-Device LAN Bandwidth Monitor</h1>"
            f"<p>LAN Subnet: <strong>{html.escape(cfg.lan_cidr)}</strong> | "
            f"Aggregate Throughput: <strong>{snap.total_mbps:.2f} Mbps</strong></p>"
            f"{svg}"
            "<h2>Active Devices</h2><table><thead><tr><th>IP</th><th>Alias</th>"
            "<th>Download</th><th>Upload</th><th>Share</th><th>Top Services</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></body></html>"
        )

    @app.get("/api/demo")
    def demo_snapshot(window_seconds: float = 10.0) -> dict[str, object]:
        return agg.aggregate(
            generate_sample_flows(), window_seconds=window_seconds, persist=True
        ).model_dump(mode="json")

    @app.post("/api/flows")
    def ingest_flows(payload: FlowsPayload) -> dict[str, object]:
        return agg.aggregate(
            payload.flows, window_seconds=payload.window_seconds, persist=True
        ).model_dump(mode="json")

    @app.post("/api/alias")
    def set_alias(payload: AliasPayload) -> dict[str, object]:
        agg.storage.set_alias(payload.ip, payload.alias)
        return {"ip": payload.ip, "alias": payload.alias}

    @app.get("/api/nics")
    def nic_counters() -> dict[str, object]:
        return {"interfaces": read_host_nic_counters()}

    return app
