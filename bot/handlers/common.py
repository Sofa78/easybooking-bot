from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.config import Settings
from bot.db.repositories import ServiceRepository, SettingsRepository, UserRepository
from bot.keyboards.common import main_menu


router = Router(name="common")


@router.message(CommandStart())
async def start(message: Message, state: FSMContext, session, settings: Settings) -> None:
    await state.clear()
    user = message.from_user
    repo = UserRepository(session)
    await repo.upsert(user.id, user.username, user.full_name, user.id in settings.admin_ids)
    company = await SettingsRepository(session).get("company_name", "EasyBooking")
    await message.answer(
        f"👋 Добро пожаловать в <b>{html.escape(company)}</b>!\n\n"
        "Здесь можно выбрать услугу и записаться на удобное время.",
        reply_markup=main_menu(user.id in settings.admin_ids),
    )


@router.message(Command("cancel"))
@router.message(F.text == "❌ Отмена")
async def cancel_flow(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu(message.from_user.id in settings.admin_ids))


@router.message(F.text == "🏠 Главное меню")
async def home(message: Message, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await message.answer("Главное меню", reply_markup=main_menu(message.from_user.id in settings.admin_ids))


@router.message(F.text == "📋 Услуги")
async def show_services(message: Message, session) -> None:
    services = await ServiceRepository(session).active()
    if not services:
        await message.answer("Список услуг пока не заполнен.")
        return
    text = ["<b>Наши услуги</b>"]
    for item in services:
        text.append(
            f"\n<b>{html.escape(item.name)}</b>\n"
            f"{html.escape(item.description)}\n"
            f"⏱ {item.duration_minutes} мин. · 💳 {html.escape(item.price_text)}"
        )
    await message.answer("\n".join(text))


@router.message(F.text == "📞 Контакты")
async def contacts(message: Message, session) -> None:
    repo = SettingsRepository(session)
    address = await repo.get("address")
    phone = await repo.get("phone")
    site = await repo.get("website")
    map_url = await repo.get("map_url")
    hours = await repo.get("working_hours_text")
    await message.answer(
        "<b>Контакты</b>\n\n"
        f"📍 {html.escape(address)}\n"
        f"📞 {html.escape(phone)}\n"
        f"🌐 <a href=\"{html.escape(site)}\">Наш сайт</a>\n"
        f"🗺 <a href=\"{html.escape(map_url)}\">Открыть карту</a>\n"
        f"🕘 {html.escape(hours)}",
        disable_web_page_preview=True,
    )


@router.message(F.text == "ℹ️ О компании")
async def about(message: Message, session) -> None:
    repo = SettingsRepository(session)
    name = await repo.get("company_name", "EasyBooking")
    text = await repo.get("about_text")
    site = await repo.get("website")
    photo = await repo.get("about_photo_url")
    caption = (
        f"<b>{html.escape(name)}</b>\n\n{html.escape(text)}\n\n"
        f"<a href=\"{html.escape(site)}\">Подробнее на сайте</a>"
    )
    if photo:
        try:
            await message.answer_photo(photo=photo, caption=caption)
            return
        except Exception:
            pass
    await message.answer(caption, disable_web_page_preview=True)
