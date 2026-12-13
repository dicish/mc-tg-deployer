from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import docker
from docker.errors import NotFound
from mcrcon import MCRcon

from mc_deployer.config import Settings
from mc_deployer.models import ServerConfig

MC_IMAGE = "itzg/docker-minecraft-server:latest"
MANAGED_LABEL = "mc-tg-deployer.managed"
SLUG_LABEL = "mc-tg-deployer.slug"


@dataclass
class ContainerStatus:
    exists: bool
    state: str  # running | exited | created | not_created | ...
    health: str = ""

    @property
    def is_running(self) -> bool:
        return self.state == "running"

    @property
    def emoji(self) -> str:
        if self.state == "running":
            return "🟢" if self.health in ("", "healthy") else "🟡"
        if self.state in ("restarting", "created"):
            return "🟡"
        return "🔴"


class DockerMinecraftManager:
    """Manages itzg/docker-minecraft-server containers via Docker Engine API."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = docker.from_env()

    def server_dir(self, slug: str) -> Path:
        path = self.settings.servers_dir / slug
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_status(self, server: ServerConfig) -> ContainerStatus:
        try:
            container = self.client.containers.get(server.resolved_container_name)
            container.reload()
            state = container.status
            health = (
                container.attrs.get("State", {})
                .get("Health", {})
                .get("Status", "")
            )
            return ContainerStatus(exists=True, state=state, health=health)
        except NotFound:
            return ContainerStatus(exists=False, state="not_created")

    def stop_all_managed(self, exclude_slug: Optional[str] = None) -> list[str]:
        """Stop any other running managed Minecraft containers to free RAM."""
        stopped: list[str] = []
        containers = self.client.containers.list(
            filters={"label": f"{MANAGED_LABEL}=true"}
        )
        for container in containers:
            slug = container.labels.get(SLUG_LABEL, "")
            if exclude_slug and slug == exclude_slug:
                continue
            container.stop(timeout=30)
            stopped.append(slug or container.name)
        return stopped

    def _build_env(self, server: ServerConfig) -> dict[str, str]:
        return {
            "EULA": "TRUE",
            "TYPE": server.core.value,
            "VERSION": server.version,
            "MEMORY": server.memory,
            "ONLINE_MODE": "TRUE" if server.online_mode else "FALSE",
            "ENABLE_RCON": "TRUE",
            "RCON_PASSWORD": server.rcon_password,
            "RCON_PORT": "25575",
            "MOTD": f"{server.name} ({server.core.value} {server.version})",
            "TZ": "Europe/Moscow",
        }

    def start_server(self, server: ServerConfig) -> list[str]:
        """Create (or recreate) and start a Minecraft server container.

        Returns a list of other server slugs that were auto-stopped.
        """
        stopped: list[str] = []
        if self.settings.auto_stop_others:
            stopped = self.stop_all_managed(exclude_slug=server.slug)

        self.server_dir(server.slug)

        # Remove stopped container with same name if present so config changes apply cleanly
        try:
            existing = self.client.containers.get(server.resolved_container_name)
            if existing.status == "running":
                return stopped
            existing.remove(force=True)
        except NotFound:
            pass

        host_data_dir = self.settings.host_server_path(server.slug)

        self.client.containers.run(
            image=MC_IMAGE,
            name=server.resolved_container_name,
            detach=True,
            environment=self._build_env(server),
            ports={
                "25565/tcp": server.port,
                "25575/tcp": ("127.0.0.1", 25575),
            },
            volumes={host_data_dir: {"bind": "/data", "mode": "rw"}},
            labels={
                MANAGED_LABEL: "true",
                SLUG_LABEL: server.slug,
            },
            restart_policy={"Name": "unless-stopped"},
            stdin_open=True,
            tty=True,
        )
        return stopped

    def stop_server(self, server: ServerConfig) -> bool:
        try:
            container = self.client.containers.get(server.resolved_container_name)
            container.stop(timeout=30)
            return True
        except NotFound:
            return False

    def restart_server(self, server: ServerConfig) -> bool:
        try:
            container = self.client.containers.get(server.resolved_container_name)
            container.restart(timeout=30)
            return True
        except NotFound:
            self.start_server(server)
            return True

    def get_logs(self, server: ServerConfig, tail: int = 40) -> str:
        try:
            container = self.client.containers.get(server.resolved_container_name)
            raw = container.logs(tail=tail).decode("utf-8", errors="replace")
            return raw.strip() or "(логи пусты)"
        except NotFound:
            return "Контейнер ещё не запускался."

    def run_rcon(self, server: ServerConfig, command: str) -> str:
        """Execute a Minecraft console command via RCON inside the container network."""
        try:
            container = self.client.containers.get(server.resolved_container_name)
            container.reload()
            if container.status != "running":
                return "Сервер не запущен."
            # Use rcon-cli built into itzg/docker-minecraft-server (works cleanly from inside Docker too)
            exit_code, output = container.exec_run(["rcon-cli", command])
            text = output.decode("utf-8", errors="replace").strip()
            if exit_code != 0 and not text:
                return f"Ошибка RCON (код {exit_code})."
            return text or "(команда выполнена, вывод пуст)"
        except NotFound:
            return "Контейнер не найден."
        except Exception:
            # Fallback to direct TCP RCON if needed
            with MCRcon("127.0.0.1", server.rcon_password, port=25575) as mcr:
                return mcr.command(command) or "(команда выполнена)"

    def delete_server(self, server: ServerConfig, delete_files: bool = True) -> None:
        try:
            container = self.client.containers.get(server.resolved_container_name)
            container.stop(timeout=15)
            container.remove(force=True)
        except NotFound:
            pass

        if delete_files:
            sdir = self.settings.servers_dir / server.slug
            if sdir.exists():
                shutil.rmtree(sdir)
