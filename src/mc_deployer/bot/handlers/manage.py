from __future__ import annotations

import asyncio
import html
import shutil
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from mc_deployer.archives import ArchiveError, create_world_backup, install_addons, install_world
from mc_deployer.bot.files import fetch_telegram_document
from mc_deployer.bot.keyboards import (
    confirm_delete_kb,
    main_menu_kb,
    server_manage_kb,
    servers_list_kb,
)
from mc_deployer.bot.states import ManageServerState
from mc_deployer.config import Settings
from mc_deployer.docker_mgr import DockerMinecraftManager
from mc_deployer.models import ServerConfig
from mc_deployer.network import get_connection_info
from mc_deployer.storage import ServerStorage
from mc_deployer.web_upload import WebUploadServer

router = Router()


def _render_server_card(
    server: ServerConfig,
    settings: Settings,
    docker_mgr: DockerMinecraftManager,
) -> tuple[str, bool]:
    st = docker_mgr.get_status(server)
    addr, hint = get_connection_info(settings, server.port)
    health_str = f" ({st.health})" if st.health else ""
    text = (
        f"{st.emoji} <b>{html.escape(server.name)}</b> (<code>{server.slug}</code>)\n\n"
        f"• Статус: <b>{st.state}{health_str}</b>\n"
        f"• Ядро: <b>{server.core.label}</b>\n"
        f"• Версия: <b>{server.version}</b>\n"
        f"• ОЗУ: <b>{server.memory}</b>\n"
        f"• Режим: <b>{'Лицензия' if server.online_mode else 'Пиратка'}</b>\n"
        f"• Моды/плагины: <b>{'да' if server.has_mods else 'нет'}</b> | "
        f"Своя карта: <b>{'да' if server.has_custom_world else 'нет'}</b>\n\n"
        f"🌐 <b>Адрес:</b> <code>{addr}</code>\n"
        f"<i>{hint}</i>"
    )
    return text, st.is_running


@router.callback_query(F.data == "menu:servers")
async def list_servers(
    callback: CallbackQuery,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    await callback.answer()
    servers = storage.list_servers()
    if not servers:
        if callback.message:
            await callback.message.edit_text(
                "🖥 У тебя пока нет созданных серверов.\nНажми «Создать сервер», чтобы развернуть первый!",
                reply_markup=main_menu_kb(),
            )
        return

    items = [(srv, docker_mgr.get_status(srv).emoji) for srv in servers]
    if callback.message:
        await callback.message.edit_text(
            "🖥 <b>Твои серверы:</b>",
            parse_mode="HTML",
            reply_markup=servers_list_kb(items),
        )


@router.callback_query(F.data.startswith("srv:view:"))
async def view_server(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    await callback.answer()
    if not server:
        if callback.message:
            await callback.message.edit_text("Сервер не найден.", reply_markup=main_menu_kb())
        return

    text, is_running = _render_server_card(server, settings, docker_mgr)
    if callback.message:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, is_running),
        )


@router.callback_query(F.data.startswith("srv:start:"))
async def start_server(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    if not server:
        await callback.answer("Сервер не найден", show_alert=True)
        return

    await callback.answer("Запускаю...")
    if callback.message:
        await callback.message.edit_text(f"⏳ Запускаю <b>{html.escape(server.name)}</b>...", parse_mode="HTML")

    try:
        stopped = await asyncio.to_thread(docker_mgr.start_server, server)
        text, is_running = _render_server_card(server, settings, docker_mgr)
        if stopped:
            text += f"\n\n⏹ Остановлены другие серверы: <code>{', '.join(stopped)}</code>"
        if callback.message:
            await callback.message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=server_manage_kb(server, is_running),
            )
    except Exception as exc:
        if callback.message:
            await callback.message.edit_text(
                f"❌ Ошибка запуска: <code>{html.escape(str(exc))}</code>",
                parse_mode="HTML",
                reply_markup=server_manage_kb(server, False),
            )


@router.callback_query(F.data.startswith("srv:stop:"))
async def stop_server(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    if not server:
        await callback.answer("Сервер не найден", show_alert=True)
        return

    await callback.answer("Останавливаю...")
    await asyncio.to_thread(docker_mgr.stop_server, server)
    text, is_running = _render_server_card(server, settings, docker_mgr)
    if callback.message:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, is_running),
        )


@router.callback_query(F.data.startswith("srv:restart:"))
async def restart_server(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    if not server:
        await callback.answer("Сервер не найден", show_alert=True)
        return

    await callback.answer("Перезапускаю...")
    await asyncio.to_thread(docker_mgr.restart_server, server)
    text, is_running = _render_server_card(server, settings, docker_mgr)
    if callback.message:
        await callback.message.edit_text(
            text,
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, is_running),
        )


@router.callback_query(F.data.startswith("srv:logs:"))
async def server_logs(
    callback: CallbackQuery,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    if not server:
        await callback.answer("Сервер не найден", show_alert=True)
        return

    await callback.answer()
    logs = await asyncio.to_thread(docker_mgr.get_logs, server, 35)
    if len(logs) > 3500:
        logs = logs[-3500:]
    st = docker_mgr.get_status(server)
    if callback.message:
        await callback.message.edit_text(
            f"📜 <b>Логи {html.escape(server.name)}:</b>\n<pre>{html.escape(logs)}</pre>",
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, st.is_running),
        )


@router.callback_query(F.data.startswith("srv:rcon:"))
async def ask_rcon(callback: CallbackQuery, state: FSMContext) -> None:
    slug = callback.data.split(":", 2)[2]
    await state.set_state(ManageServerState.waiting_rcon)
    await state.update_data(target_slug=slug)
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            "⌨️ Введи команду для консоли Minecraft (без слеша, например <code>op Steve</code> или <code>list</code>).\n"
            "Для отмены: /cancel",
            parse_mode="HTML",
        )


@router.message(ManageServerState.waiting_rcon)
async def exec_rcon(
    message: Message,
    state: FSMContext,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    await state.clear()
    server = storage.get(data.get("target_slug", ""))
    if not server:
        await message.answer("Сервер не найден.")
        return

    cmd = (message.text or "").strip().lstrip("/")
    if not cmd:
        await message.answer("Пустая команда.")
        return

    output = await asyncio.to_thread(docker_mgr.run_rcon, server, cmd)
    st = docker_mgr.get_status(server)
    await message.answer(
        f"⌨️ <code>/{html.escape(cmd)}</code>\n<pre>{html.escape(output[:3500])}</pre>",
        parse_mode="HTML",
        reply_markup=server_manage_kb(server, st.is_running),
    )


@router.callback_query(F.data.startswith("srv:addons:"))
async def ask_addons(
    callback: CallbackQuery,
    state: FSMContext,
    upload_server: WebUploadServer,
) -> None:
    slug = callback.data.split(":", 2)[2]
    await state.set_state(ManageServerState.waiting_addons)
    await state.update_data(target_slug=slug)
    await callback.answer()
    if callback.message:
        web_link = upload_server.create_upload_url(slug, "addons", callback.message.chat.id)
        await callback.message.answer(
            "📦 <b>Загрузка модов/плагинов</b>\n\n"
            "• До 20 МБ — кидай <code>.zip</code> / <code>.jar</code> прямо в чат.\n"
            f"• Большой архив (без лимита) — через браузер:\n{web_link}\n\n"
            "После загрузки сделай рестарт сервера. Отмена: /cancel",
            parse_mode="HTML",
        )


@router.message(ManageServerState.waiting_addons, F.document)
async def upload_addons_existing(
    message: Message,
    state: FSMContext,
    bot: Bot,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    await state.clear()
    server = storage.get(data.get("target_slug", ""))
    if not server or not message.document:
        return

    msg = await message.answer("⏳ Распаковываю...")
    tmp_file = None
    try:
        tmp_file = await fetch_telegram_document(bot, message.document, settings.use_local_bot_api)
        count = await asyncio.to_thread(
            install_addons,
            tmp_file,
            docker_mgr.server_dir(server.slug),
            server.core.addons_subdir,
        )
        server.has_mods = True
        storage.save(server)
        st = docker_mgr.get_status(server)
        await msg.edit_text(
            f"✅ Установлено .jar файлов: <b>{count}</b>. Перезапусти сервер, чтобы они подхватились.",
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, st.is_running),
        )
    except ArchiveError as exc:
        await msg.edit_text(f"❌ {exc}")
    finally:
        if tmp_file and tmp_file.parent.exists():
            shutil.rmtree(tmp_file.parent, ignore_errors=True)


@router.callback_query(F.data.startswith("srv:world:"))
async def ask_world(
    callback: CallbackQuery,
    state: FSMContext,
    upload_server: WebUploadServer,
) -> None:
    slug = callback.data.split(":", 2)[2]
    await state.set_state(ManageServerState.waiting_world)
    await state.update_data(target_slug=slug)
    await callback.answer()
    if callback.message:
        web_link = upload_server.create_upload_url(slug, "world", callback.message.chat.id)
        await callback.message.answer(
            "🗺 <b>Загрузка карты</b>\n\n"
            "• До 20 МБ — кидай <code>.zip</code> (с <code>level.dat</code>) прямо в чат.\n"
            f"• Большая карта (без лимита) — через браузер:\n{web_link}\n\n"
            "⚠️ Текущая папка <code>world/</code> будет заменена! Лучше остановить сервер перед загрузкой.\n"
            "Отмена: /cancel",
            parse_mode="HTML",
        )


@router.message(ManageServerState.waiting_world, F.document)
async def upload_world_existing(
    message: Message,
    state: FSMContext,
    bot: Bot,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    await state.clear()
    server = storage.get(data.get("target_slug", ""))
    if not server or not message.document:
        return

    msg = await message.answer("⏳ Распаковываю карту...")
    tmp_file = None
    try:
        tmp_file = await fetch_telegram_document(bot, message.document, settings.use_local_bot_api)
        world_name = await asyncio.to_thread(
            install_world,
            tmp_file,
            docker_mgr.server_dir(server.slug),
        )
        server.has_custom_world = True
        storage.save(server)
        st = docker_mgr.get_status(server)
        await msg.edit_text(
            f"✅ Карта <b>{html.escape(world_name)}</b> установлена! Перезапусти сервер.",
            parse_mode="HTML",
            reply_markup=server_manage_kb(server, st.is_running),
        )
    except ArchiveError as exc:
        await msg.edit_text(f"❌ {exc}")
    finally:
        if tmp_file and tmp_file.parent.exists():
            shutil.rmtree(tmp_file.parent, ignore_errors=True)


@router.callback_query(F.data.startswith("srv:backup:"))
async def backup_world(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    if not server:
        await callback.answer("Сервер не найден", show_alert=True)
        return

    await callback.answer("Делаю бэкап...")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        archive = await asyncio.to_thread(
            create_world_backup,
            docker_mgr.server_dir(server.slug),
            settings.backups_dir,
            server.slug,
            ts,
        )
        size_mb = archive.stat().st_size / (1024 * 1024)
        if callback.message:
            await callback.message.answer_document(
                FSInputFile(archive),
                caption=f"💾 Бэкап мира <b>{html.escape(server.name)}</b> ({size_mb:.1f} MB)",
                parse_mode="HTML",
            )
    except ArchiveError as exc:
        if callback.message:
            await callback.message.answer(f"❌ {exc}")
    except Exception as exc:
        if callback.message:
            await callback.message.answer(f"❌ Ошибка бэкапа: <code>{html.escape(str(exc))}</code>", parse_mode="HTML")


@router.callback_query(F.data.startswith("srv:del_ask:"))
async def ask_delete(callback: CallbackQuery, storage: ServerStorage) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    await callback.answer()
    if not server or not callback.message:
        return
    await callback.message.edit_text(
        f"⚠️ Точно удалить сервер <b>{html.escape(server.name)}</b>, его контейнер и все файлы мира?",
        parse_mode="HTML",
        reply_markup=confirm_delete_kb(slug),
    )


@router.callback_query(F.data.startswith("srv:del_yes:"))
async def confirm_delete(
    callback: CallbackQuery,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    slug = callback.data.split(":", 2)[2]
    server = storage.get(slug)
    await callback.answer("Удаляю...")
    if server:
        await asyncio.to_thread(docker_mgr.delete_server, server, True)
        storage.delete(slug)
    if callback.message:
        await callback.message.edit_text(
            f"🗑 Сервер <code>{slug}</code> удалён.",
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )
