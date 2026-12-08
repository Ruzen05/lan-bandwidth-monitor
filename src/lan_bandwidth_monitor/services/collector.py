"""Pure-Python IPv4/TCP/UDP decoder, NIC counter sampler, and synthetic LAN flows."""

from __future__ import annotations

import socket
import struct
from typing import Literal

import psutil

from lan_bandwidth_monitor.models import TrafficFlow

WELL_KNOWN_PORTS = {
    22: "SSH",
    53: "DNS",
    80: "HTTP",
    443: "HTTPS/QUIC",
    445: "SMB",
    1935: "RTMP",
    3478: "STUN/WebRTC",
    5000: "DevAPI",
    8000: "HTTP-Alt",
}


def port_to_service(port: int, protocol: str) -> str:
    """Map well-known port numbers to readable application protocol names."""
    if port in WELL_KNOWN_PORTS:
        return f"{WELL_KNOWN_PORTS[port]} ({port}/{protocol})"
    return f"{port}/{protocol}" if port else protocol


def decode_ipv4_packet(raw_packet: bytes) -> TrafficFlow:
    """Decode an IPv4 packet (or Ethernet+IPv4 frame) into a TrafficFlow."""
    offset = 14 if len(raw_packet) >= 34 and raw_packet[12:14] == b"\x08\x00" else 0
    if len(raw_packet) - offset < 20:
        raise ValueError("Packet shorter than minimum 20-byte IPv4 header")

    ver_ihl, _tos, total_len, _id, _flags, _ttl, proto, _chk, src, dst = struct.unpack(
        "!BBHHHBBH4s4s", raw_packet[offset : offset + 20]
    )
    version = ver_ihl >> 4
    ihl_bytes = (ver_ihl & 0x0F) * 4
    if version != 4 or ihl_bytes < 20:
        raise ValueError("Not a valid IPv4 header")

    src_ip = socket.inet_ntoa(src)
    dst_ip = socket.inet_ntoa(dst)
    proto_map: dict[int, Literal["TCP", "UDP", "ICMP", "OTHER"]] = {
        1: "ICMP",
        6: "TCP",
        17: "UDP",
    }
    proto_name = proto_map.get(proto, "OTHER")
    l4_offset = offset + ihl_bytes
    src_port = 0
    dst_port = 0
    if proto in {6, 17} and len(raw_packet) >= l4_offset + 4:
        src_port, dst_port = struct.unpack("!HH", raw_packet[l4_offset : l4_offset + 4])

    return TrafficFlow(
        src_ip=src_ip,
        dst_ip=dst_ip,
        protocol=proto_name,
        src_port=src_port,
        dst_port=dst_port,
        bytes_count=total_len,
    )


def encode_ipv4_tcp_packet(
    src_ip: str,
    dst_ip: str,
    src_port: int,
    dst_port: int,
    payload_size: int = 1200,
    proto: int = 6,
) -> bytes:
    """Build a synthetic IPv4+TCP/UDP wire packet (for testing and packet-level demos)."""
    total_len = 20 + 4 + payload_size
    ip_hdr = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        total_len,
        1,
        0,
        64,
        proto,
        0,
        socket.inet_aton(src_ip),
        socket.inet_aton(dst_ip),
    )
    l4_hdr = struct.pack("!HH", src_port, dst_port)
    return ip_hdr + l4_hdr


def read_host_nic_counters() -> dict[str, dict[str, int]]:
    """Read per-NIC cumulative bytes sent/received via psutil cleanly."""
    counters = psutil.net_io_counters(pernic=True)
    return {
        nic: {
            "bytes_sent": int(stats.bytes_sent),
            "bytes_recv": int(stats.bytes_recv),
        }
        for nic, stats in counters.items()
    }


def generate_sample_flows() -> list[TrafficFlow]:
    """Generate realistic multi-device LAN flows across streaming, dev, gaming, & IoT."""
    return [
        # Smart TV streaming 4K video (~38 MB download over 10s = ~30 Mbps)
        TrafficFlow(
            src_ip="151.101.1.69",
            dst_ip="192.168.1.42",
            protocol="TCP",
            src_port=443,
            dst_port=51200,
            bytes_count=38_000_000,
        ),
        TrafficFlow(
            src_ip="192.168.1.42",
            dst_ip="151.101.1.69",
            protocol="TCP",
            src_port=51200,
            dst_port=443,
            bytes_count=920_000,
        ),
        # Developer workstation uploading backup + cloning repos
        TrafficFlow(
            src_ip="192.168.1.10",
            dst_ip="140.82.121.4",
            protocol="TCP",
            src_port=49152,
            dst_port=22,
            bytes_count=12_500_000,
        ),
        TrafficFlow(
            src_ip="140.82.121.4",
            dst_ip="192.168.1.10",
            protocol="TCP",
            src_port=22,
            dst_port=49152,
            bytes_count=4_200_000,
        ),
        # Gaming PC Steam CDN patch download
        TrafficFlow(
            src_ip="162.254.193.7",
            dst_ip="192.168.1.77",
            protocol="UDP",
            src_port=443,
            dst_port=60111,
            bytes_count=75_000_000,
        ),
        # Mobile phone light DNS + HTTPS browsing
        TrafficFlow(
            src_ip="1.1.1.1",
            dst_ip="192.168.1.105",
            protocol="UDP",
            src_port=53,
            dst_port=41002,
            bytes_count=48_000,
        ),
        TrafficFlow(
            src_ip="192.168.1.105",
            dst_ip="172.217.16.46",
            protocol="TCP",
            src_port=41003,
            dst_port=443,
            bytes_count=310_000,
        ),
    ]
