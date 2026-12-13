from __future__ import annotations

import socket
from typing import Optional

import psutil

from mc_deployer.config import Settings


def _get_interface_ipv4(interface_prefix: str) -> Optional[str]:
    addrs = psutil.net_if_addrs()
    for iface, iface_addrs in addrs.items():
        if interface_prefix and not iface.startswith(interface_prefix):
            continue
        for addr in iface_addrs:
            if addr.family == socket.AF_INET and not addr.address.startswith("127."):
                return addr.address
    return None


def get_lan_ip() -> str:
    for prefix in ("wlan", "wlp", "eth", "enp", "eno"):
        ip = _get_interface_ipv4(prefix)
        if ip:
            return ip
    return _get_interface_ipv4("") or "127.0.0.1"


def get_connection_info(settings: Settings, port: int) -> tuple[str, str]:
    """Return (address_to_copy, human_readable_hint) for players."""
    configured = settings.server_public_address.strip()
    mode = settings.tunnel_mode

    if configured:
        mode_labels = {
            "playit": "Туннель playit.gg (друзьям ничего ставить не нужно)",
            "frp": "Свой VPS (FRP-туннель)",
            "radmin": "Radmin VPN (через Windows-мост)",
            "zerotier": "VPN-сеть (ZeroTier / Tailscale)",
            "manual": "Внешний адрес",
        }
        return configured, mode_labels.get(mode, "Адрес подключения")

    if mode == "zerotier":
        prefix = settings.vpn_interface.strip() or "zt"
        vpn_ip = _get_interface_ipv4(prefix) or _get_interface_ipv4("tailscale")
        if vpn_ip:
            return f"{vpn_ip}:{port}", "VPN-сеть (ZeroTier / Tailscale)"

    lan_ip = get_lan_ip()
    hint = (
        f"Публичный адрес не задан (режим: {mode}). "
        "Укажи SERVER_PUBLIC_ADDRESS в .env — пока показан локальный LAN-адрес."
    )
    return f"{lan_ip}:{port}", hint
