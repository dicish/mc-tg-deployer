from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ServerCore(str, Enum):
    VANILLA = "VANILLA"
    PAPER = "PAPER"
    PURPUR = "PURPUR"
    FABRIC = "FABRIC"
    FORGE = "FORGE"
    NEOFORGE = "NEOFORGE"

    @property
    def label(self) -> str:
        return {
            ServerCore.VANILLA: "Vanilla",
            ServerCore.PAPER: "Paper (плагины)",
            ServerCore.PURPUR: "Purpur (плагины+)",
            ServerCore.FABRIC: "Fabric (моды)",
            ServerCore.FORGE: "Forge (моды)",
            ServerCore.NEOFORGE: "NeoForge (моды)",
        }[self]

    @property
    def supports_mods(self) -> bool:
        return self in {ServerCore.FABRIC, ServerCore.FORGE, ServerCore.NEOFORGE}

    @property
    def supports_plugins(self) -> bool:
        return self in {ServerCore.PAPER, ServerCore.PURPUR}

    @property
    def addons_subdir(self) -> str:
        return "plugins" if self.supports_plugins else "mods"


def slugify_name(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-_")
    return slug[:32] or f"mc-{secrets.token_hex(3)}"


class ServerConfig(BaseModel):
    slug: str
    name: str
    core: ServerCore
    version: str = "LATEST"
    memory: str = "4G"
    online_mode: bool = False
    port: int = 25565
    rcon_password: str = Field(default_factory=lambda: secrets.token_hex(12))
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    has_mods: bool = False
    has_custom_world: bool = False
    container_name: Optional[str] = None

    @property
    def resolved_container_name(self) -> str:
        return self.container_name or f"mc-srv-{self.slug}"
