from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from mc_deployer.models import ServerConfig, ServerCore


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать сервер", callback_data="menu:create")],
            [InlineKeyboardButton(text="🖥 Мои серверы", callback_data="menu:servers")],
            [InlineKeyboardButton(text="📊 Статус ноута и сети", callback_data="menu:status")],
        ]
    )


def cores_kb() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text=ServerCore.VANILLA.label, callback_data="core:VANILLA"),
            InlineKeyboardButton(text=ServerCore.PAPER.label, callback_data="core:PAPER"),
        ],
        [
            InlineKeyboardButton(text=ServerCore.PURPUR.label, callback_data="core:PURPUR"),
            InlineKeyboardButton(text=ServerCore.FABRIC.label, callback_data="core:FABRIC"),
        ],
        [
            InlineKeyboardButton(text=ServerCore.FORGE.label, callback_data="core:FORGE"),
            InlineKeyboardButton(text=ServerCore.NEOFORGE.label, callback_data="core:NEOFORGE"),
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def versions_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="LATEST (последняя)", callback_data="ver:LATEST"),
                InlineKeyboardButton(text="1.21.4", callback_data="ver:1.21.4"),
            ],
            [
                InlineKeyboardButton(text="1.21.1", callback_data="ver:1.21.1"),
                InlineKeyboardButton(text="1.20.1", callback_data="ver:1.20.1"),
            ],
            [
                InlineKeyboardButton(text="1.19.2", callback_data="ver:1.19.2"),
                InlineKeyboardButton(text="1.16.5", callback_data="ver:1.16.5"),
                InlineKeyboardButton(text="1.12.2", callback_data="ver:1.12.2"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


def memory_kb(max_gb: int = 10) -> InlineKeyboardMarkup:
    options = [gb for gb in (2, 4, 6, 8, 10) if gb <= max_gb]
    buttons = [InlineKeyboardButton(text=f"{gb} GB", callback_data=f"mem:{gb}G") for gb in options]
    rows = [buttons[i : i + 3] for i in range(0, len(buttons), 3)]
    rows.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def online_mode_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🏴‍☠️ Пиратка (offline)", callback_data="online:false"),
                InlineKeyboardButton(text="✅ Лицензия (online)", callback_data="online:true"),
            ],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


def skip_or_done_kb(skip_cb: str, label: str = "⏭ Пропустить") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=label, callback_data=skip_cb)],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
        ]
    )


def servers_list_kb(servers: list[tuple[ServerConfig, str]]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{emoji} {srv.name} ({srv.core.value} {srv.version})",
                callback_data=f"srv:view:{srv.slug}",
            )
        ]
        for srv, emoji in servers
    ]
    rows.append([InlineKeyboardButton(text="➕ Создать сервер", callback_data="menu:create")])
    rows.append([InlineKeyboardButton(text="⬅️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def server_manage_kb(server: ServerConfig, is_running: bool) -> InlineKeyboardMarkup:
    slug = server.slug
    power_row = (
        [
            InlineKeyboardButton(text="⏹ Стоп", callback_data=f"srv:stop:{slug}"),
            InlineKeyboardButton(text="🔄 Рестарт", callback_data=f"srv:restart:{slug}"),
        ]
        if is_running
        else [InlineKeyboardButton(text="▶️ Запустить", callback_data=f"srv:start:{slug}")]
    )

    addon_label = "📦 Загрузить плагины" if server.core.supports_plugins else "📦 Загрузить моды"
    rows = [
        power_row,
        [
            InlineKeyboardButton(text="📜 Логи", callback_data=f"srv:logs:{slug}"),
            InlineKeyboardButton(text="⌨️ RCON команда", callback_data=f"srv:rcon:{slug}"),
        ],
        [
            InlineKeyboardButton(text=addon_label, callback_data=f"srv:addons:{slug}"),
            InlineKeyboardButton(text="🗺 Загрузить карту", callback_data=f"srv:world:{slug}"),
        ],
        [
            InlineKeyboardButton(text="💾 Бэкап мира", callback_data=f"srv:backup:{slug}"),
            InlineKeyboardButton(text="🗑 Удалить", callback_data=f"srv:del_ask:{slug}"),
        ],
        [
            InlineKeyboardButton(text="🔄 Обновить", callback_data=f"srv:view:{slug}"),
            InlineKeyboardButton(text="⬅️ К списку", callback_data="menu:servers"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_delete_kb(slug: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Да, удалить сервер и файлы",
                    callback_data=f"srv:del_yes:{slug}",
                )
            ],
            [InlineKeyboardButton(text="⬅️ Отмена", callback_data=f"srv:view:{slug}")],
        ]
    )
