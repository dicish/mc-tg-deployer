from __future__ import annotations

import asyncio
import html
import logging
import secrets
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

from aiohttp import web
from aiogram import Bot

from mc_deployer.archives import ArchiveError, install_addons, install_world
from mc_deployer.config import Settings
from mc_deployer.docker_mgr import DockerMinecraftManager
from mc_deployer.network import get_lan_ip
from mc_deployer.storage import ServerStorage

logger = logging.getLogger("mc_deployer.web_upload")

UploadKind = Literal["addons", "world"]


@dataclass
class UploadTicket:
    token: str
    slug: str
    kind: UploadKind
    chat_id: int
    expires_at: float
    from_wizard: bool = False


class UploadTokenManager:
    def __init__(self, ttl_seconds: int = 1800) -> None:
        self.ttl_seconds = ttl_seconds
        self._tickets: dict[str, UploadTicket] = {}

    def _cleanup(self) -> None:
        now = time.time()
        expired = [k for k, v in self._tickets.items() if v.expires_at <= now]
        for k in expired:
            del self._tickets[k]

    def create(
        self,
        slug: str,
        kind: UploadKind,
        chat_id: int,
        from_wizard: bool = False,
    ) -> UploadTicket:
        self._cleanup()
        token = secrets.token_urlsafe(24)
        ticket = UploadTicket(
            token=token,
            slug=slug,
            kind=kind,
            chat_id=chat_id,
            expires_at=time.time() + self.ttl_seconds,
            from_wizard=from_wizard,
        )
        self._tickets[token] = ticket
        return ticket

    def get(self, token: str) -> Optional[UploadTicket]:
        self._cleanup()
        return self._tickets.get(token)


UPLOAD_HTML = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Загрузка — {title}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0;
         display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 16px; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 28px;
           max-width: 480px; width: 100%; box-shadow: 0 20px 50px rgba(0,0,0,.4); }}
  h1 {{ margin: 0 0 8px; font-size: 20px; }}
  p {{ margin: 0 0 20px; color: #94a3b8; font-size: 14px; line-height: 1.5; }}
  .drop {{ border: 2px dashed #475569; border-radius: 12px; padding: 36px 20px; text-align: center;
           cursor: pointer; transition: .15s; background: #0f172a; }}
  .drop.over {{ border-color: #38bdf8; background: #0c4a6e33; }}
  input[type=file] {{ display: none; }}
  .btn {{ display: inline-block; margin-top: 12px; padding: 10px 18px; border-radius: 8px;
          background: #0284c7; color: #fff; font-weight: 600; font-size: 14px; border: 0; cursor: pointer; }}
  .progress {{ margin-top: 18px; height: 10px; background: #0f172a; border-radius: 999px; overflow: hidden; display: none; }}
  .bar {{ height: 100%; width: 0%; background: linear-gradient(90deg, #38bdf8, #22c55e); transition: width .1s; }}
  .status {{ margin-top: 14px; font-size: 14px; white-space: pre-wrap; }}
  .ok {{ color: #4ade80; }}
  .err {{ color: #f87171; }}
</style>
</head>
<body>
  <div class="card">
    <h1>{title}</h1>
    <p>{subtitle}</p>
    <div id="drop" class="drop">
      <div>Перетащи файл сюда</div>
      <button type="button" class="btn" id="pick">Выбрать файл</button>
      <input type="file" id="file" accept="{accept}" />
    </div>
    <div class="progress" id="prog"><div class="bar" id="bar"></div></div>
    <div class="status" id="status"></div>
  </div>
<script>
const drop = document.getElementById('drop');
const input = document.getElementById('file');
const pick = document.getElementById('pick');
const prog = document.getElementById('prog');
const bar = document.getElementById('bar');
const statusEl = document.getElementById('status');

pick.onclick = () => input.click();
drop.ondragover = (e) => {{ e.preventDefault(); drop.classList.add('over'); }};
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = (e) => {{
  e.preventDefault();
  drop.classList.remove('over');
  if (e.dataTransfer.files.length) upload(e.dataTransfer.files[0]);
}};
input.onchange = () => {{ if (input.files.length) upload(input.files[0]); }};

function upload(file) {{
  prog.style.display = 'block';
  bar.style.width = '0%';
  statusEl.className = 'status';
  statusEl.textContent = 'Загружаю ' + file.name + ' (' + (file.size / 1048576).toFixed(1) + ' MB)...';

  const xhr = new XMLHttpRequest();
  xhr.open('POST', window.location.pathname, true);
  xhr.upload.onprogress = (e) => {{
    if (e.lengthComputable) {{
      const pct = Math.round((e.loaded / e.total) * 100);
      bar.style.width = pct + '%';
      statusEl.textContent = pct < 100
        ? 'Загрузка: ' + pct + '% (' + (e.loaded / 1048576).toFixed(1) + ' / ' + (e.total / 1048576).toFixed(1) + ' MB)'
        : 'Распаковываю архив на сервере...';
    }}
  }};
  xhr.onload = () => {{
    try {{
      const data = JSON.parse(xhr.responseText);
      if (xhr.status === 200 && data.ok) {{
        bar.style.width = '100%';
        statusEl.className = 'status ok';
        statusEl.textContent = '✅ ' + data.message + '\\nМожешь вернуться в Telegram.';
      }} else {{
        statusEl.className = 'status err';
        statusEl.textContent = '❌ ' + (data.error || 'Ошибка загрузки');
      }}
    }} catch {{
      statusEl.className = 'status err';
      statusEl.textContent = '❌ Ошибка ответа сервера (HTTP ' + xhr.status + ')';
    }}
  }};
  xhr.onerror = () => {{
    statusEl.className = 'status err';
    statusEl.textContent = '❌ Ошибка сети при загрузке.';
  }};
  const fd = new FormData();
  fd.append('file', file);
  xhr.send(fd);
}}
</script>
</body>
</html>
"""


class WebUploadServer:
    def __init__(
        self,
        settings: Settings,
        storage: ServerStorage,
        docker_mgr: DockerMinecraftManager,
        bot: Bot,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.docker_mgr = docker_mgr
        self.bot = bot
        self.tokens = UploadTokenManager()
        self._runner: Optional[web.AppRunner] = None

    def base_url(self) -> str:
        configured = self.settings.web_upload_public_url.strip().rstrip("/")
        if configured:
            return configured
        return f"http://{get_lan_ip()}:{self.settings.web_upload_port}"

    def create_upload_url(
        self,
        slug: str,
        kind: UploadKind,
        chat_id: int,
        from_wizard: bool = False,
    ) -> str:
        ticket = self.tokens.create(slug=slug, kind=kind, chat_id=chat_id, from_wizard=from_wizard)
        return f"{self.base_url()}/upload/{ticket.token}"

    async def start(self) -> None:
        if not self.settings.web_upload_enabled:
            return
        app = web.Application(client_max_size=0)  # Stream arbitrary file sizes
        app.router.add_get("/health", self._handle_health)
        app.router.add_get("/upload/{token}", self._handle_get)
        app.router.add_post("/upload/{token}", self._handle_post)

        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, host="0.0.0.0", port=self.settings.web_upload_port)
        await site.start()
        logger.info("Web upload server listening on 0.0.0.0:%s", self.settings.web_upload_port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None

    async def _handle_health(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    async def _handle_get(self, request: web.Request) -> web.Response:
        token = request.match_info["token"]
        ticket = self.tokens.get(token)
        if not ticket:
            return web.Response(text="Ссылка недействительна или истекла. Запроси новую в Telegram.", status=404)

        server = self.storage.get(ticket.slug)
        if not server:
            return web.Response(text="Сервер не найден.", status=404)

        if ticket.kind == "world":
            title = f"🗺 Карта для «{html.escape(server.name)}»"
            subtitle = "Загрузи .zip архив с миром Minecraft (внутри должен быть level.dat). Без лимита по размеру."
            accept = ".zip"
        else:
            kind_label = "плагинов" if server.core.supports_plugins else "модов"
            title = f"📦 Загрузка {kind_label} — «{html.escape(server.name)}»"
            subtitle = f"Загрузи .zip архив или .jar файл для папки {server.core.addons_subdir}/. Можно загружать несколько файлов подряд."
            accept = ".zip,.jar"

        page = UPLOAD_HTML.format(title=title, subtitle=subtitle, accept=accept)
        return web.Response(text=page, content_type="text/html")

    async def _handle_post(self, request: web.Request) -> web.Response:
        token = request.match_info["token"]
        ticket = self.tokens.get(token)
        if not ticket:
            return web.json_response({"ok": False, "error": "Ссылка истекла."}, status=404)

        server = self.storage.get(ticket.slug)
        if not server:
            return web.json_response({"ok": False, "error": "Сервер не найден."}, status=404)

        reader = await request.multipart()
        field = await reader.next()
        if not field or field.name != "file":
            return web.json_response({"ok": False, "error": "Файл не передан."}, status=400)

        filename = Path(field.filename or "upload.zip").name
        tmp_dir = Path(tempfile.mkdtemp(prefix="mc_web_upload_"))
        dest = tmp_dir / filename

        try:
            with dest.open("wb") as out:
                while True:
                    chunk = await field.read_chunk(size=1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)

            if ticket.kind == "world":
                world_name = await asyncio.to_thread(
                    install_world, dest, self.docker_mgr.server_dir(server.slug)
                )
                server.has_custom_world = True
                self.storage.save(server)
                msg_text = f"Карта «{world_name}» установлена в world/!"
                tg_text = (
                    f"🌐 ✅ Через веб-загрузчик установлена карта <b>{html.escape(world_name)}</b> "
                    f"для сервера <b>{html.escape(server.name)}</b>."
                )
            else:
                count = await asyncio.to_thread(
                    install_addons,
                    dest,
                    self.docker_mgr.server_dir(server.slug),
                    server.core.addons_subdir,
                )
                server.has_mods = True
                self.storage.save(server)
                msg_text = f"Установлено .jar файлов: {count} в {server.core.addons_subdir}/."
                tg_text = (
                    f"🌐 ✅ Через веб-загрузчик установлено <b>{count}</b> .jar файлов "
                    f"в <code>{server.core.addons_subdir}/</code> сервера <b>{html.escape(server.name)}</b>."
                )

            try:
                await self.bot.send_message(ticket.chat_id, tg_text, parse_mode="HTML")
            except Exception as notify_exc:
                logger.warning("Failed to send Telegram upload notification: %s", notify_exc)

            return web.json_response({"ok": True, "message": msg_text})
        except ArchiveError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)
        except Exception as exc:
            logger.exception("Web upload failed")
            return web.json_response({"ok": False, "error": str(exc)}, status=500)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
