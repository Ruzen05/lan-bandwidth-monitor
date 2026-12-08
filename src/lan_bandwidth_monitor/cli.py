"""Typer + Rich CLI for per-device LAN bandwidth inspection and host NIC monitoring."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from lan_bandwidth_monitor.config import BandwidthConfig
from lan_bandwidth_monitor.services.aggregator import BandwidthAggregator
from lan_bandwidth_monitor.services.collector import (
    generate_sample_flows,
    read_host_nic_counters,
)
from lan_bandwidth_monitor.web import create_web_app

app = typer.Typer(
    name="bw-monitor",
    help="Identify which LAN devices consume bandwidth across download, upload, and protocols.",
    no_args_is_help=True,
)
console = Console()


def _make_agg(db_path: Path | None, lan_cidr: str | None) -> BandwidthAggregator:
    cfg = BandwidthConfig.from_env()
    updates: dict[str, object] = {}
    if db_path is not None:
        updates["db_path"] = db_path
    if lan_cidr is not None:
        updates["lan_cidr"] = lan_cidr
    if updates:
        cfg = cfg.model_copy(update=updates)
    return BandwidthAggregator(config=cfg)


@app.command()
def demo(
    window: Annotated[float, typer.Option()] = 10.0,
    db_path: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Display top bandwidth-consuming LAN devices from realistic sample traffic."""
    agg = _make_agg(db_path, None)
    snap = agg.aggregate(generate_sample_flows(), window_seconds=window, persist=True)

    table = Table(title=f"LAN Bandwidth Top Talkers ({snap.total_mbps:.2f} Mbps total)")
    table.add_column("Device IP", style="cyan")
    table.add_column("Alias")
    table.add_column("Down (Mbps)", justify="right", style="green")
    table.add_column("Up (Mbps)", justify="right", style="yellow")
    table.add_column("Share", justify="right")
    table.add_column("Top Services")
    for d in snap.devices:
        table.add_row(
            d.ip,
            d.alias or "-",
            f"{d.download_mbps:.2f}",
            f"{d.upload_mbps:.2f}",
            f"{d.share_pct:.1f}%",
            ", ".join(d.top_services),
        )
    console.print(table)
    for alert in snap.spike_alerts:
        console.print(f"[bold red]ALERT:[/bold red] {alert}")


@app.command()
def alias(
    ip: Annotated[str, typer.Argument(help="LAN IP address")],
    name: Annotated[str, typer.Argument(help="Friendly device name")],
    db_path: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Save a friendly host label for a LAN IP address."""
    agg = _make_agg(db_path, None)
    agg.storage.set_alias(ip, name)
    console.print(f"[green]Mapped[/green] {ip} -> {name}")


@app.command()
def nics() -> None:
    """Print cumulative RX/TX bytes across local host network interfaces."""
    table = Table(title="Host Network Interfaces")
    table.add_column("Interface", style="cyan")
    table.add_column("Received (MB)", justify="right")
    table.add_column("Sent (MB)", justify="right")
    for name, c in read_host_nic_counters().items():
        table.add_row(
            name,
            f"{c['bytes_recv'] / 1_048_576:.2f}",
            f"{c['bytes_sent'] / 1_048_576:.2f}",
        )
    console.print(table)


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:
    """Launch the FastAPI LAN Bandwidth Monitor web dashboard."""
    uvicorn.run(create_web_app(), host=host, port=port)
