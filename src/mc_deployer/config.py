from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram
    bot_token: str = ""
    allowed_users: list[int] = []

    # Local Telegram Bot API
    use_local_bot_api: bool = True
    local_bot_api_url: str = "http://telegram-bot-api:8081"
    tg_proxy_url: str = ""

    # Paths inside the bot container
    servers_dir: Path = Path("./servers")
    backups_dir: Path = Path("./backups")
    state_file: Path = Path("./data/servers.json")

    # Absolute path on host for Docker-out-of-Docker bind mounts
    host_servers_dir: str = ""

    # Minecraft defaults
    mc_port: int = 25565
    default_memory: str = "4G"
    max_memory_gb: int = 10
    auto_stop_others: bool = True

    # Networking
    tunnel_mode: Literal["playit", "frp", "radmin", "zerotier", "manual"] = "playit"
    server_public_address: str = ""
    vpn_interface: str = ""

    @field_validator("allowed_users", mode="before")
    @classmethod
    def parse_allowed_users(cls, value: object) -> list[int]:
        if isinstance(value, list):
            return [int(v) for v in value]
        if isinstance(value, int):
            return [value]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            return [int(part.strip()) for part in raw.split(",") if part.strip()]
        return []

    def host_server_path(self, server_slug: str) -> str:
        """Return the host filesystem path for a server's /data bind mount."""
        base = self.host_servers_dir.strip() or str(self.servers_dir.resolve())
        return f"{base.rstrip('/')}/{server_slug}"
