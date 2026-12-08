"""Tests for packet decoding, per-device bandwidth attribution, spikes, API, and CLI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from lan_bandwidth_monitor.cli import app as cli_app
from lan_bandwidth_monitor.config import BandwidthConfig
from lan_bandwidth_monitor.services.aggregator import BandwidthAggregator, render_usage_svg
from lan_bandwidth_monitor.services.collector import (
    decode_ipv4_packet,
    encode_ipv4_tcp_packet,
    generate_sample_flows,
)
from lan_bandwidth_monitor.web import create_web_app


def test_ipv4_packet_decoder_and_lan_attribution(tmp_path: Path) -> None:
    raw_pkt = encode_ipv4_tcp_packet(
        src_ip="192.168.1.10",
        dst_ip="1.1.1.1",
        src_port=55555,
        dst_port=443,
        payload_size=1400,
    )
    flow = decode_ipv4_packet(raw_pkt)
    assert flow.src_ip == "192.168.1.10"
    assert flow.dst_ip == "1.1.1.1"
    assert flow.protocol == "TCP"
    assert flow.dst_port == 443
    assert flow.bytes_count == 1424

    cfg = BandwidthConfig(
        db_path=tmp_path / "bw.db",
        lan_cidr="192.168.1.0/24",
        spike_threshold_mbps=50.0,
    )
    agg = BandwidthAggregator(config=cfg)
    agg.storage.set_alias("192.168.1.77", "Gaming PC")
    snap = agg.aggregate(generate_sample_flows(), window_seconds=10.0)

    # 192.168.1.77 downloaded 75 MB over 10s = 60.0 Mbps -> top consumer & triggers spike alert
    top = snap.devices[0]
    assert top.ip == "192.168.1.77"
    assert top.alias == "Gaming PC"
    assert top.download_mbps == 60.0
    assert len(snap.spike_alerts) == 1
    assert "Gaming PC" in snap.spike_alerts[0]
    assert "<svg" in render_usage_svg(snap)

    # SQLite cumulative persistence check
    totals = agg.storage.list_totals()
    assert totals[0]["download_bytes"] == 75_000_000


def test_web_api_and_cli(tmp_path: Path) -> None:
    cfg = BandwidthConfig(db_path=tmp_path / "web_bw.db")
    client = TestClient(create_web_app(config=cfg))
    assert (
        client.post(
            "/api/alias", json={"ip": "192.168.1.42", "alias": "Living Room TV"}
        ).status_code
        == 200
    )
    assert client.get("/").status_code == 200

    demo = client.get("/api/demo").json()
    assert demo["total_bytes"] > 0
    assert any(d["alias"] == "Living Room TV" for d in demo["devices"])
    assert "interfaces" in client.get("/api/nics").json()

    runner = CliRunner()
    res = runner.invoke(cli_app, ["demo", "--db-path", str(tmp_path / "cli_bw.db")])
    assert res.exit_code == 0
    assert "192.168.1.77" in res.output
