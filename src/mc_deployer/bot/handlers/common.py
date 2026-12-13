from __future__ import annotations

import psutil
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from mc_deployer.bot.keyboards import main_menu_kb
from mc_deployer.config import Settings
from mc_deployer.docker_mgr import DockerMinecraftManager
from mc_deployer.network import get_connection_info
from mc_deployer.storage import ServerStorage

router = Router()


def _format_status(settings: Settings, storage: ServerStorage, docker_mgr: DockerMinecraftManager) -> str:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    cpu_pct = psutil.cpu_percent(interval=0.2)
    servers = storage.list_servers()
    running = [s.name for s in servers if docker_mgr.get_status(s).is_running]

    addr, hint = get_connection_info(settings, settings.mc_port)
    running_str = ", ".join(running) if running else "нет активных"

    return (
        "📊 <b>Статус ноута</b>\n\n"
        f"• CPU: <b>{cpu_pct:.0f}%</b> ({psutil.cpu_count()} потоков)\n"
        f"• RAM: <b>{vm.available / (1024**3):.1f} GB</b> свободно из <b>{vm.total / (1024**3):.1f} GB</b>\n"
        f"• Диск: <b>{disk.free / (1024**3):.1f} GB</b> свободно\n"
        f"• Серверов создано: <b>{len(servers)}</b> (запущено: <b>{running_str}</b>)\n\n"
        f"🌐 <b>Адрес подключения:</b> <code>{addr}</code>\n"
        f"<i>{hint}</i>"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "👋 <b>Minecraft Server Deployer</b>\n\n"
        "Создавай серверы прямо с телефона: выбирай ядро, версию, закидывай моды или карту "
        "(до 2 ГБ) и получай готовый IP для друзей.",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )


@router.message(Command("cancel"))
@router.callback_query(F.data == "cancel")
async def handle_cancel(event: Message | CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if isinstance(event, CallbackQuery):
        await event.answer("Отменено")
        if event.message:
            await event.message.edit_text(
                "Действие отменено. Выбери пункт меню:",
                reply_markup=main_menu_kb(),
            )
    else:
        await event.answer("Действие отменено.", reply_markup=main_menu_kb())


@router.callback_query(F.data == "menu:home")
async def menu_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "🏠 <b>Главное меню</b>",
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )


@router.callback_query(F.data == "menu:status")
async def menu_status(
    callback: CallbackQuery,
    settings: Settings,
    storage: ServerStorage,
    docker_mgr: DockerMinecraftManager,
) -> None:
    await callback.answer()
    text = _format_status(settings, storage, docker_mgr)
    if callback.message:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu_kb())
