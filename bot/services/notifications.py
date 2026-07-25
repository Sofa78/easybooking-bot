from __future__ import annotations

from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.config import Settings
from bot.db.models import Appointment, AppointmentStatus, Review
from bot.db.session import Database
from bot.utils import appointment_text


class NotificationService:
    def __init__(self, database: Database, bot: Bot, settings: Settings) -> None:
        self.database = database
        self.bot = bot
        self.settings = settings

    async def process(self) -> None:
        now = datetime.now(self.settings.timezone)
        async with self.database.session() as session:
            items = list(await session.scalars(
                select(Appointment)
                .options(selectinload(Appointment.user), selectinload(Appointment.service))
                .where(Appointment.status == AppointmentStatus.CONFIRMED)
            ))
            for item in items:
                starts = datetime.combine(item.booking_date, item.booking_time).replace(tzinfo=self.settings.timezone)
                delta = starts - now
                if timedelta(hours=23, minutes=30) <= delta <= timedelta(hours=24, minutes=30) and not item.reminder_day_sent:
                    item.reminder_day_sent = await self._send(
                        item, "⏰ Напоминаем: ваша запись уже завтра!"
                    )
                if timedelta(minutes=45) <= delta <= timedelta(hours=1, minutes=15) and not item.reminder_hour_sent:
                    item.reminder_hour_sent = await self._send(
                        item, "⏰ До вашей записи остался примерно час."
                    )
                visit_ends = starts + timedelta(minutes=item.service.duration_minutes)
                if now >= visit_ends and not item.review_requested:
                    item.review_requested = await self._request_review(item)
            await session.commit()

    async def _send(self, item: Appointment, title: str) -> bool:
        try:
            await self.bot.send_message(item.user.telegram_id, title + "\n\n" + appointment_text(item))
            return True
        except Exception:
            return False

    async def _request_review(self, item: Appointment) -> bool:
        buttons = [[
            InlineKeyboardButton(text=f"{rating} ⭐", callback_data=f"review:{item.id}:{rating}")
            for rating in range(1, 6)
        ]]
        try:
            await self.bot.send_message(
                item.user.telegram_id,
                f"Как прошла ваша запись №{item.id}? Оцените обслуживание:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            )
            return True
        except Exception:
            return False
