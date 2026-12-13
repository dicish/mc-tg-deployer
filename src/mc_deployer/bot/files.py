from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from aiogram import Bot
from aiogram.types import Document


async def fetch_telegram_document(bot: Bot, document: Document, use_local_api: bool) -> Path:
    """Download or copy a Telegram Document to a temporary local file and return its Path.

    With local telegram-bot-api (TELEGRAM_LOCAL=1), file.file_path is already an
    absolute path inside the shared volume (/var/lib/telegram-bot-api/...), supporting up to 2 GB.
    """
    tg_file = await bot.get_file(document.file_id)
    filename = document.file_name or "upload.zip"
    tmp_dir = Path(tempfile.mkdtemp(prefix="mc_upload_"))
    dest = tmp_dir / filename

    if use_local_api and tg_file.file_path:
        local_src = Path(tg_file.file_path)
        if local_src.exists():
            shutil.copy2(local_src, dest)
            return dest

    if not tg_file.file_path:
        raise RuntimeError("Telegram не вернул путь к файлу.")

    await bot.download_file(tg_file.file_path, destination=dest)
    return dest
