# lan-bandwidth-monitor

[![CI](https://github.com/Ruzen05/lan-bandwidth-monitor/actions/workflows/ci.yml/badge.svg)](https://github.com/Ruzen05/lan-bandwidth-monitor/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A per-device LAN bandwidth monitor that attributes IPv4/TCP/UDP traffic flows against your local CIDR subnet (`192.168.1.0/24`), calculates download/upload throughput (Mbps) and top services per device, persists cumulative usage + friendly device aliases in SQLite, flags bandwidth spikes, and renders inline SVG throughput bars in a FastAPI dashboard and Rich CLI.

## Architecture

```mermaid
flowchart LR
    Pkts["Raw IPv4/TCP/UDP Packets or Flows"] --> Decoder["Pure-Python L3/L4 Header Decoder"]
    NICs["psutil Per-NIC Counters"] --> Agg
    Decoder --> Agg["BandwidthAggregator (LAN CIDR Attribution & Mbps)"]
    Agg --> SQLite["SQLite Usage Totals & Device Aliases"]
    Agg --> UI["FastAPI Dashboard (SVG Bars) & Rich CLI"]
```

## Quickstart

```bash
uv sync --dev

# Label a known LAN IP and inspect demo top talkers
uv run bw-monitor alias 192.168.1.77 "Gaming PC"
uv run bw-monitor demo

# Inspect live local host NIC traffic counters
uv run bw-monitor nics

# Launch web dashboard on http://127.0.0.1:8000
uv run bw-monitor serve
```

## Running Tests

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
```
