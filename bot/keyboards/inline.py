from __future__ import annotations

from datetime import date, time

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db.models import Service


def services_keyboard(services: list[Service], prefix: str = "book_service") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for service in services:
        builder.button(text=f"{service.name} · {service.price_text}", callback_data=f"{prefix}:{service.id}")
    builder.adjust(1)
    return builder.as_markup()


def dates_keyboard(days: list[date]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    weekdays = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
    for day in days:
        builder.button(text=f"{weekdays[day.weekday()]}, {day:%d.%m}", callback_data=f"book_date:{day.isoformat()}")
    builder.adjust(2)
    return builder.as_markup()


def times_keyboard(slots: list[time]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for slot in slots:
        builder.button(text=slot.strftime("%H:%M"), callback_data=f"book_time:{slot.strftime('%H:%M')}")
    builder.adjust(3)
    return builder.as_markup()


def confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data="book_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="book_abort")],
    ])


def cancel_appointment_keyboard(appointment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отменить запись", callback_data=f"user_cancel:{appointment_id}")]
    ])


def admin_appointment_keyboard(appointment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"admin_confirm:{appointment_id}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"admin_reject:{appointment_id}"),
    ]])


def settings_keyboard() -> InlineKeyboardMarkup:
    labels = {
        "company_name": "Название", "about_text": "О компании", "address": "Адрес",
        "phone": "Телефон", "website": "Сайт", "map_url": "Ссылка на карту",
        "about_photo_url": "Фото компании",
        "working_hours_text": "Часы работы",
    }
    builder = InlineKeyboardBuilder()
    for key, label in labels.items():
        builder.button(text=label, callback_data=f"setting:{key}")
    builder.adjust(2)
    return builder.as_markup()
