from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path


class ArchiveError(ValueError):
    """Raised when an uploaded archive is invalid or unsafe."""


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    if not zipfile.is_zipfile(archive_path):
        raise ArchiveError("Файл не является корректным ZIP-архивом.")

    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            member_path = (dest_dir / member.filename).resolve()
            if not str(member_path).startswith(str(dest_resolved)):
                raise ArchiveError(f"Небезопасный путь внутри архива: {member.filename}")
        zf.extractall(dest_dir)


def install_addons(source_file: Path, server_dir: Path, subdir: str = "mods") -> int:
    """Install .jar mod/plugin or a .zip archive of .jar files into server_dir/<subdir>.

    Returns the number of .jar files installed.
    """
    target_dir = server_dir / subdir
    target_dir.mkdir(parents=True, exist_ok=True)

    suffix = source_file.suffix.lower()
    if suffix == ".jar":
        shutil.copy2(source_file, target_dir / source_file.name)
        return 1

    if suffix != ".zip":
        raise ArchiveError("Поддерживаются только файлы .zip или .jar.")

    with tempfile.TemporaryDirectory(prefix="mc_addons_") as tmp:
        tmp_path = Path(tmp)
        _safe_extract_zip(source_file, tmp_path)

        jars = [
            p
            for p in tmp_path.rglob("*.jar")
            if "__MACOSX" not in p.parts and not p.name.startswith("._")
        ]
        if not jars:
            raise ArchiveError("В архиве не найдено ни одного .jar файла.")

        for jar in jars:
            shutil.copy2(jar, target_dir / jar.name)

        return len(jars)


def install_world(archive_path: Path, server_dir: Path) -> str:
    """Extract a world .zip archive into server_dir/world, auto-detecting level.dat."""
    if archive_path.suffix.lower() != ".zip":
        raise ArchiveError("Карта должна быть упакована в .zip архив.")

    world_dir = server_dir / "world"
    with tempfile.TemporaryDirectory(prefix="mc_world_") as tmp:
        tmp_path = Path(tmp)
        _safe_extract_zip(archive_path, tmp_path)

        level_files = [
            p
            for p in tmp_path.rglob("level.dat")
            if "__MACOSX" not in p.parts and not p.name.startswith("._")
        ]
        if not level_files:
            raise ArchiveError(
                "В архиве не найден файл level.dat — это не похоже на папку мира Minecraft."
            )

        # Pick the shallowest level.dat (the actual world root)
        world_root = min(level_files, key=lambda p: len(p.parts)).parent

        if world_dir.exists():
            shutil.rmtree(world_dir)
        shutil.copytree(world_root, world_dir)
        return world_root.name


def create_world_backup(server_dir: Path, backups_dir: Path, server_slug: str, timestamp: str) -> Path:
    """Zip server_dir/world into backups_dir and return the created archive path."""
    world_dir = server_dir / "world"
    if not world_dir.exists():
        raise ArchiveError("Папка мира (world) ещё не создана — сначала запусти сервер хотя бы раз.")

    backups_dir.mkdir(parents=True, exist_ok=True)
    archive_base = backups_dir / f"{server_slug}_world_{timestamp}"
    archive_file = shutil.make_archive(str(archive_base), "zip", root_dir=world_dir)
    return Path(archive_file)
