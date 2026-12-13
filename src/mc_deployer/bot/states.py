from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class CreateServerState(StatesGroup):
    name = State()
    core = State()
    version = State()
    memory = State()
    online_mode = State()
    addons = State()
    world = State()


class ManageServerState(StatesGroup):
    waiting_rcon = State()
    waiting_addons = State()
    waiting_world = State()
