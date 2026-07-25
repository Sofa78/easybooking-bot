from __future__ import annotations

import asyncio
import logging

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import Settings
from bot.db.session import Database
from bot.handlers import register_handlers
from bot.middlewares.database import DatabaseMiddleware
from bot.services.bootstrap import seed_defaults
from bot.services.notifications import NotificationService
from bot.services.demo import seed_demo_data
from bot.web.app import create_web_app


async def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    database = Database(settings.database_url)
    await database.create_schema()
    async with database.session() as session:
        await seed_defaults(session)
        if settings.demo_mode:
            await seed_demo_data(session, settings.timezone)

    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["settings"] = settings
    middleware = DatabaseMiddleware(database)
    dispatcher.message.middleware(middleware)
    dispatcher.callback_query.middleware(middleware)
    register_handlers(dispatcher)

    notifications = NotificationService(database, bot, settings)
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(notifications.process, "interval", minutes=5, max_instances=1, coalesce=True)
    scheduler.start()

    web_config = uvicorn.Config(
        create_web_app(database, settings, bot),
        host=settings.web_host,
        port=settings.web_port,
        log_level=settings.log_level.lower(),
    )
    web_server = uvicorn.Server(web_config)

    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await asyncio.gather(dispatcher.start_polling(bot), web_server.serve())
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
