from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class AllowedUsersMiddleware(BaseMiddleware):
    """Restricts bot access to Telegram user IDs listed in ALLOWED_USERS."""

    def __init__(self, allowed_users: list[int]) -> None:
        self.allowed_users = set(allowed_users)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if not self.allowed_users or (user and user.id in self.allowed_users):
            return await handler(event, data)

        uid = user.id if user else "unknown"
        if isinstance(event, Message):
            await event.answer(
                f"⛔ Нет доступа. Твой Telegram ID: <code>{uid}</code>\n"
                "Добавь его в <code>ALLOWED_USERS</code> в файле <code>.env</code>.",
                parse_mode="HTML",
            )
        elif isinstance(event, CallbackQuery):
            await event.answer("⛔ Нет доступа.", show_alert=True)
        return None
