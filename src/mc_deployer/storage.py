from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from mc_deployer.models import ServerConfig


class ServerStorage:
    """Simple JSON-backed store for managed Minecraft server definitions."""

    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file
        self.state_file.parent.mkdir(parents=True, exist_ok=True)

    def _load_raw(self) -> dict[str, dict]:
        if not self.state_file.exists():
            return {}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        return {}

    def _save_raw(self, data: dict[str, dict]) -> None:
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_file)

    def list_servers(self) -> list[ServerConfig]:
        raw = self._load_raw()
        return [ServerConfig.model_validate(item) for item in raw.values()]

    def get(self, slug: str) -> Optional[ServerConfig]:
        raw = self._load_raw()
        item = raw.get(slug)
        return ServerConfig.model_validate(item) if item else None

    def save(self, server: ServerConfig) -> None:
        raw = self._load_raw()
        raw[server.slug] = server.model_dump(mode="json")
        self._save_raw(raw)

    def delete(self, slug: str) -> bool:
        raw = self._load_raw()
        if slug not in raw:
            return False
        del raw[slug]
        self._save_raw(raw)
        return True
