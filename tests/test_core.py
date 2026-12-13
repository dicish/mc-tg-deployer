from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from mc_deployer.archives import ArchiveError, create_world_backup, install_addons, install_world
from mc_deployer.config import Settings
from mc_deployer.models import ServerConfig, ServerCore, slugify_name
from mc_deployer.network import get_connection_info
from mc_deployer.storage import ServerStorage


def test_slugify_name() -> None:
    assert slugify_name("My Cool Server!") == "my-cool-server"
    assert slugify_name("  Fabric_1.21  ") == "fabric_1-21"


def test_storage_crud(tmp_path: Path) -> None:
    store = ServerStorage(tmp_path / "servers.json")
    assert store.list_servers() == []

    srv = ServerConfig(slug="survival", name="Survival", core=ServerCore.FABRIC, version="1.21.1")
    store.save(srv)
    assert len(store.list_servers()) == 1
    assert store.get("survival") is not None
    assert store.get("survival").core == ServerCore.FABRIC

    assert store.delete("survival") is True
    assert store.delete("survival") is False
    assert store.list_servers() == []


def test_install_addons_zip_and_jar(tmp_path: Path) -> None:
    server_dir = tmp_path / "srv"
    zip_path = tmp_path / "mods.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("mods/sodium.jar", b"fake-jar-1")
        zf.writestr("mods/lithium.jar", b"fake-jar-2")
        zf.writestr("README.txt", b"ignore me")

    count = install_addons(zip_path, server_dir, subdir="mods")
    assert count == 2
    assert (server_dir / "mods" / "sodium.jar").exists()
    assert (server_dir / "mods" / "lithium.jar").exists()

    single_jar = tmp_path / "iris.jar"
    single_jar.write_bytes(b"fake-jar-3")
    assert install_addons(single_jar, server_dir, subdir="mods") == 1
    assert (server_dir / "mods" / "iris.jar").exists()


def test_install_world_nested_and_backup(tmp_path: Path) -> None:
    server_dir = tmp_path / "srv"
    world_zip = tmp_path / "my_map.zip"
    with zipfile.ZipFile(world_zip, "w") as zf:
        zf.writestr("CoolMap/level.dat", b"level-data")
        zf.writestr("CoolMap/region/r.0.0.mca", b"region-data")

    root_name = install_world(world_zip, server_dir)
    assert root_name == "CoolMap"
    assert (server_dir / "world" / "level.dat").exists()
    assert (server_dir / "world" / "region" / "r.0.0.mca").exists()

    backup = create_world_backup(server_dir, tmp_path / "backups", "srv", "20261213")
    assert backup.exists()
    assert zipfile.is_zipfile(backup)


def test_install_world_missing_level_dat(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("just_a_file.txt", b"hello")

    with pytest.raises(ArchiveError):
        install_world(bad_zip, tmp_path / "srv")


def test_network_connection_info() -> None:
    s = Settings(tunnel_mode="playit", server_public_address="play.example.joinmc.link")
    addr, hint = get_connection_info(s, 25565)
    assert addr == "play.example.joinmc.link"
    assert "playit.gg" in hint


def test_mask_proxy_url() -> None:
    from mc_deployer.main import mask_proxy_url

    assert mask_proxy_url("socks5://user:secret123@1.2.3.4:1080") == "socks5://user:***@1.2.3.4:1080"
    assert mask_proxy_url("http://proxy.local:8080") == "http://proxy.local:8080"


def test_upload_token_and_worker_session() -> None:
    from mc_deployer.main import build_bot_session
    from mc_deployer.web_upload import UploadTokenManager

    mgr = UploadTokenManager(ttl_seconds=60)
    ticket = mgr.create(slug="survival", kind="mods" if False else "addons", chat_id=12345)
    assert mgr.get(ticket.token) is not None
    assert mgr.get("invalid-token") is None

    s = Settings(use_local_bot_api=False, bot_api_url="https://tg-proxy.example.workers.dev")
    session = build_bot_session(s)
    assert session is not None
    assert "tg-proxy.example.workers.dev" in session.api.base
