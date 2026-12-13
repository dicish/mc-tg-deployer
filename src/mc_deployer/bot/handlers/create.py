from __future__ import annotations

import asyncio
import shutil

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from mc_deployer.archives import ArchiveError, install_addons, install_world
from mc_deployer.bot.files import fetch_telegram_document
from mc_deployer.bot.keyboards import (
    cores_kb,
    memory_kb,
    online_mode_kb,
    server_manage_kb,
    skip_or_done_kb,
    versions_kb,
)
from mc_deployer.bot.states import CreateServerState
from mc_deployer.config import Settings
from mc_deployer.docker_mgr import DockerMinecraftManager
from mc_deployer.models import ServerConfig, ServerCore, slugify_name
from mc_deployer.network import get_connection_info
from mc_deployer.storage import ServerStorage
from mc_deployer.web_upload import WebUploadServer

router = Router()


@router.callback_query(F.data == "menu:create")
async def start_create(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(CreateServerState.name)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "➕ <b>Создание нового сервера (шаг 1/6)</b>\n\n"
            "Введи название сервера (например: <code>выживание-2026</code> или <code>create-mod</code>):",
            parse_mode="HTML",
        )


@router.message(CreateServerState.name)
async def step_name(message: Message, state: FSMContext, storage: ServerStorage) -> None:
    raw_name = (message.text or "").strip()
    if not raw_name:
        await message.answer("Отправь текстовое название сервера.")
        return

    slug = slugify_name(raw_name)
    if storage.get(slug):
        await message.answer(
            f"Сервер с идентификатором <code>{slug}</code> уже существует. Введи другое название:",
            parse_mode="HTML",
        )
        return

    await state.update_data(name=raw_name, slug=slug)
    await state.set_state(CreateServerState.core)
    await message.answer(
        f"Название: <b>{raw_name}</b> (<code>{slug}</code>)\n\n"
        "<b>Шаг 2/6:</b> Выбери ядро сервера:",
        parse_mode="HTML",
        reply_markup=cores_kb(),
    )


@router.callback_query(CreateServerState.core, F.data.startswith("core:"))
async def step_core(callback: CallbackQuery, state: FSMContext) -> None:
    core_value = callback.data.split(":", 1)[1]
    core = ServerCore(core_value)
    await state.update_data(core=core.value)
    await state.set_state(CreateServerState.version)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"Ядро: <b>{core.label}</b>\n\n"
            "<b>Шаг 3/6:</b> Выбери версию Minecraft или просто напиши её в чат (например <code>1.20.4</code>):",
            parse_mode="HTML",
            reply_markup=versions_kb(),
        )


@router.callback_query(CreateServerState.version, F.data.startswith("ver:"))
async def step_version_cb(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    version = callback.data.split(":", 1)[1]
    await state.update_data(version=version)
    await state.set_state(CreateServerState.memory)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"Версия: <b>{version}</b>\n\n"
            "<b>Шаг 4/6:</b> Сколько ОЗУ выделить серверу?",
            parse_mode="HTML",
            reply_markup=memory_kb(settings.max_memory_gb),
        )


@router.message(CreateServerState.version)
async def step_version_text(message: Message, state: FSMContext, settings: Settings) -> None:
    version = (message.text or "").strip()
    if not version or len(version) > 24:
        await message.answer("Введи корректную версию, например <code>1.21.1</code>.", parse_mode="HTML")
        return
    await state.update_data(version=version)
    await state.set_state(CreateServerState.memory)
    await message.answer(
        f"Версия: <b>{version}</b>\n\n"
        "<b>Шаг 4/6:</b> Сколько ОЗУ выделить серверу?",
        parse_mode="HTML",
        reply_markup=memory_kb(settings.max_memory_gb),
    )


@router.callback_query(CreateServerState.memory, F.data.startswith("mem:"))
async def step_memory(callback: CallbackQuery, state: FSMContext) -> None:
    memory = callback.data.split(":", 1)[1]
    await state.update_data(memory=memory)
    await state.set_state(CreateServerState.online_mode)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            f"Память: <b>{memory}</b>\n\n"
            "<b>Шаг 5/6:</b> Режим проверки аккаунтов (лицензия или пиратка)?",
            parse_mode="HTML",
            reply_markup=online_mode_kb(),
        )


@router.callback_query(CreateServerState.online_mode, F.data.startswith("online:"))
async def step_online_mode(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
    upload_server: WebUploadServer,
) -> None:
    online = callback.data.split(":", 1)[1] == "true"
    data = await state.get_data()

    server = ServerConfig(
        slug=data["slug"],
        name=data["name"],
        core=ServerCore(data["core"]),
        version=data["version"],
        memory=data["memory"],
        online_mode=online,
        port=settings.mc_port,
    )
    storage.save(server)
    docker_mgr.server_dir(server.slug)

    await state.update_data(created_slug=server.slug)
    await callback.answer()

    if server.core == ServerCore.VANILLA:
        await state.set_state(CreateServerState.world)
        if callback.message:
            await callback.message.edit_text(
                "<b>Шаг 6/6: Карта мира</b>\n\n"
                "• До 20 МБ — кидай <code>.zip</code> прямо сюда.\n"
                f"• Большой архив (без лимита) — загрузи через браузер:\n{upload_server.create_upload_url(server.slug, 'world', callback.message.chat.id, True)}\n\n"
                "Или нажми «Пропустить», чтобы сгенерировать новый мир:",
                parse_mode="HTML",
                reply_markup=skip_or_done_kb("create:finish", "🚀 Пропустить и запустить"),
            )
    else:
        await state.set_state(CreateServerState.addons)
        kind = "плагины" if server.core.supports_plugins else "моды"
        if callback.message:
            await callback.message.edit_text(
                f"<b>Шаг 6/6: Загрузка ({kind})</b>\n\n"
                f"• До 20 МБ — кидай <code>.zip</code> / <code>.jar</code> прямо сюда.\n"
                f"• Большая сборка (без лимита) — загрузи через браузер:\n{upload_server.create_upload_url(server.slug, 'addons', callback.message.chat.id, True)}\n\n"
                "Когда закончишь — нажми «Далее».",
                parse_mode="HTML",
                reply_markup=skip_or_done_kb("create:to_world", "➡️ Далее (к карте)"),
            )


@router.message(CreateServerState.addons, F.document)
async def step_upload_addons(
    message: Message,
    state: FSMContext,
    bot: Bot,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    server = storage.get(data["created_slug"])
    if not server or not message.document:
        return

    status_msg = await message.answer("⏳ Принимаю и распаковываю файл...")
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
        await status_msg.edit_text(
            f"✅ Установлено файлов (.jar): <b>{count}</b> в папку <code>{server.core.addons_subdir}/</code>.\n"
            "Можешь закинуть ещё файлы или нажать «Далее».",
            parse_mode="HTML",
            reply_markup=skip_or_done_kb("create:to_world", "➡️ Далее (к карте)"),
        )
    except ArchiveError as exc:
        await status_msg.edit_text(f"❌ {exc}")
    except Exception as exc:
        await status_msg.edit_text(f"❌ Ошибка при установке: <code>{exc}</code>", parse_mode="HTML")
    finally:
        if tmp_file and tmp_file.parent.exists():
            shutil.rmtree(tmp_file.parent, ignore_errors=True)


@router.callback_query(CreateServerState.addons, F.data == "create:to_world")
async def step_to_world(
    callback: CallbackQuery,
    state: FSMContext,
    upload_server: WebUploadServer,
) -> None:
    data = await state.get_data()
    slug = data.get("created_slug", "")
    await state.set_state(CreateServerState.world)
    await callback.answer()
    if callback.message:
        web_link = upload_server.create_upload_url(slug, "world", callback.message.chat.id, True)
        await callback.message.edit_text(
            "🗺 <b>Карта мира (опционально)</b>\n\n"
            "• До 20 МБ — кидай <code>.zip</code> (с <code>level.dat</code>) прямо сюда.\n"
            f"• Большая карта (без лимита) — загрузи через браузер:\n{web_link}\n\n"
            "Или нажми кнопку ниже, чтобы запустить сервер:",
            parse_mode="HTML",
            reply_markup=skip_or_done_kb("create:finish", "🚀 Запустить сервер"),
        )


@router.message(CreateServerState.world, F.document)
async def step_upload_world(
    message: Message,
    state: FSMContext,
    bot: Bot,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    server = storage.get(data["created_slug"])
    if not server or not message.document:
        return

    status_msg = await message.answer("⏳ Принимаю и распаковываю карту...")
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
        await status_msg.edit_text(
            f"✅ Карта <b>{world_name}</b> установлена в <code>world/</code>!\n"
            "Нажми кнопку ниже, чтобы развернуть и запустить сервер:",
            parse_mode="HTML",
            reply_markup=skip_or_done_kb("create:finish", "🚀 Запустить сервер"),
        )
    except ArchiveError as exc:
        await status_msg.edit_text(f"❌ {exc}")
    except Exception as exc:
        await status_msg.edit_text(f"❌ Ошибка при распаковке карты: <code>{exc}</code>", parse_mode="HTML")
    finally:
        if tmp_file and tmp_file.parent.exists():
            shutil.rmtree(tmp_file.parent, ignore_errors=True)


@router.callback_query(CreateServerState.world, F.data == "create:finish")
async def step_finish(
    callback: CallbackQuery,
    state: FSMContext,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    data = await state.get_data()
    slug = data.get("created_slug")
    await state.clear()
    await callback.answer("Запускаю сервер...")

    server = storage.get(slug) if slug else None
    if not server:
        if callback.message:
            await callback.message.edit_text("❌ Сервер не найден.")
        return

    if callback.message:
        await callback.message.edit_text(
            f"🚀 Поднимаю Docker-контейнер для <b>{server.name}</b>...\n"
            "<i>При первом запуске Docker скачает образ и ядро — это может занять 1–3 минуты.</i>",
            parse_mode="HTML",
        )

    try:
        stopped = await asyncio.to_thread(docker_mgr.start_server, server)
        addr, hint = get_connection_info(settings, server.port)
        stopped_note = (
            f"\n⏹ Автоматически остановлены: <code>{', '.join(stopped)}</code>"
            if stopped
            else ""
        )
        text = (
            f"✅ <b>Сервер «{server.name}» запущен!</b>\n\n"
            f"• Ядро: <b>{server.core.label}</b>\n"
            f"• Версия: <b>{server.version}</b>\n"
            f"• ОЗУ: <b>{server.memory}</b>\n"
            f"• Режим: <b>{'Лицензия' if server.online_mode else 'Пиратка'}</b>"
            f"{stopped_note}\n\n"
            f"🌐 <b>IP для подключения:</b> <code>{addr}</code>\n"
            f"<i>{hint}</i>\n\n"
            "<i>Подсказка: нажми «📜 Логи», чтобы увидеть, когда генерация мира закончится (Done!).</i>"
        )
        if callback.message:
            await callback.message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=server_manage_kb(server, is_running=True),
            )
    except Exception as exc:
        if callback.message:
            await callback.message.edit_text(
                f"❌ Не удалось запустить сервер:\n<code>{exc}</code>",
                parse_mode="HTML",
                reply_markup=server_manage_kb(server, is_running=False),
            )
