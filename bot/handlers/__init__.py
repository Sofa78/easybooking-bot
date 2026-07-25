from aiogram import Dispatcher

from bot.handlers import admin, booking, common


def register_handlers(dispatcher: Dispatcher) -> None:
    dispatcher.include_router(common.router)
    dispatcher.include_router(booking.router)
    dispatcher.include_router(admin.router)
