from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer

from mc_deployer.bot.handlers import common, create, manage
from mc_deployer.bot.middlewares import AllowedUsersMiddleware
from mc_deployer.config import Settings
from mc_deployer.docker_mgr import DockerMinecraftManager
from mc_deployer.storage import ServerStorage
from mc_deployer.web_upload import WebUploadServer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mc_deployer")


def mask_proxy_url(url: str) -> str:
    """Return proxy URL with password masked for safe logging."""
    parts = urlsplit(url.strip())
    if not parts.scheme:
        return url
    host_port = parts.hostname or ""
    if parts.port:
        host_port = f"{host_port}:{parts.port}"
    if parts.username:
        return f"{parts.scheme}://{parts.username}:***@{host_port}"
    return f"{parts.scheme}://{host_port}"


def build_bot_session(settings: Settings) -> AiohttpSession | None:
    if settings.use_local_bot_api:
        logger.info("Using local Telegram Bot API at %s", settings.local_bot_api_url)
        api_server = TelegramAPIServer.from_base(settings.local_bot_api_url, is_local=True)
        return AiohttpSession(api=api_server)

    api_server = None
    if settings.bot_api_url.strip():
        base = settings.bot_api_url.strip().rstrip("/")
        logger.info("Using custom Telegram Bot API endpoint: %s", base)
        api_server = TelegramAPIServer.from_base(base)

    proxy = settings.tg_proxy_url.strip() or None
    if proxy:
        logger.info("Using direct Telegram proxy: %s", mask_proxy_url(proxy))

    if api_server or proxy:
        return AiohttpSession(api=api_server, proxy=proxy)

    return None


async def run() -> None:
    settings = Settings()
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN не задан. Заполни .env перед запуском.")

    settings.servers_dir.mkdir(parents=True, exist_ok=True)
    settings.backups_dir.mkdir(parents=True, exist_ok=True)

    storage = ServerStorage(settings.state_file)
    docker_mgr = DockerMinecraftManager(settings)

    session = build_bot_session(settings)
    bot = Bot(token=settings.bot_token, session=session)
    dp = Dispatcher()

    upload_server = WebUploadServer(settings, storage, docker_mgr, bot)
    await upload_server.start()

    mw = AllowedUsersMiddleware(settings.allowed_users)
    dp.message.middleware(mw)
    dp.callback_query.middleware(mw)

    dp["settings"] = settings
    dp["storage"] = storage
    dp["docker_mgr"] = docker_mgr
    dp["upload_server"] = upload_server

    dp.include_router(common.router)
    dp.include_router(create.router)
    dp.include_router(manage.router)

    logger.info(
        "Starting mc-tg-deployer bot (tunnel_mode=%s, web_upload=%s)...",
        settings.tunnel_mode,
        upload_server.base_url() if settings.web_upload_enabled else "disabled",
    )
    try:
        await dp.start_polling(bot)
    finally:
        await upload_server.stop()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
