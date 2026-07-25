from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.config import Settings
from bot.db.models import AppointmentStatus, PaymentStatus
from bot.db.repositories import AppointmentRepository, SettingsRepository, UserRepository
from bot.keyboards.common import admin_menu
from bot.keyboards.inline import admin_appointment_keyboard, settings_keyboard
from bot.services.booking import BookingService
from bot.services.calendar import GoogleCalendarService
from bot.states import SettingsStates
from bot.utils import appointment_text


router = Router(name="admin")
EDITABLE_SETTINGS = {
    "company_name", "about_text", "address", "phone", "website", "map_url",
    "about_photo_url", "working_hours_text"
}


def is_admin(user_id: int, settings: Settings) -> bool:
    return user_id in settings.admin_ids


@router.message(F.text == "🔐 Панель администратора")
async def open_admin(message: Message, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    await message.answer("🔐 <b>Панель администратора</b>", reply_markup=admin_menu())


@router.message(F.text == "📥 Новые заявки")
async def pending(message: Message, session, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    items = await AppointmentRepository(session).pending()
    if not items:
        await message.answer("Новых заявок нет.")
        return
    await message.answer(f"<b>Новые заявки: {len(items)}</b>")
    for item in items:
        await message.answer(
            appointment_text(item, include_client=True),
            reply_markup=admin_appointment_keyboard(item.id),
        )


@router.message(F.text == "📅 Все записи")
async def all_appointments(message: Message, session, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    items = await AppointmentRepository(session).all_recent()
    if not items:
        await message.answer("Записей пока нет.")
        return
    await message.answer(f"<b>Последние записи: {len(items)}</b>")
    for item in items:
        await message.answer(appointment_text(item, include_client=True))


async def set_status(callback: CallbackQuery, session, settings: Settings, bot: Bot, status: AppointmentStatus) -> None:
    if not is_admin(callback.from_user.id, settings):
        await callback.answer("Недостаточно прав", show_alert=True)
        return
    appointment_id = int(callback.data.split(":")[1])
    repo = AppointmentRepository(session)
    item = await repo.by_id(appointment_id)
    if not item:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if (
        status == AppointmentStatus.CONFIRMED
        and item.payment_status == PaymentStatus.PENDING
    ):
        await callback.answer("Сначала дождитесь предоплаты", show_alert=True)
        return
    if not await BookingService(repo, SettingsRepository(session)).change_status(item, status):
        await callback.answer("Статус этой заявки уже изменён", show_alert=True)
        return
    await session.flush()
    if status == AppointmentStatus.CONFIRMED and not item.calendar_event_id:
        try:
            item.calendar_event_id = await GoogleCalendarService(settings).create_event(item)
        except Exception:
            item.calendar_event_id = None
    await callback.message.edit_text(appointment_text(item, include_client=True))
    result = "подтверждена ✅" if status == AppointmentStatus.CONFIRMED else "отклонена ❌"
    try:
        await bot.send_message(
            item.user.telegram_id,
            f"Ваша запись №{item.id} {result}.\n\n" + appointment_text(item),
        )
    except Exception:
        pass
    await callback.answer(f"Заявка {result}")


@router.callback_query(F.data.startswith("admin_confirm:"))
async def confirm(callback: CallbackQuery, session, settings: Settings, bot: Bot) -> None:
    await set_status(callback, session, settings, bot, AppointmentStatus.CONFIRMED)


@router.callback_query(F.data.startswith("admin_reject:"))
async def reject(callback: CallbackQuery, session, settings: Settings, bot: Bot) -> None:
    await set_status(callback, session, settings, bot, AppointmentStatus.REJECTED)


@router.message(F.text == "👥 Клиенты")
async def clients(message: Message, session, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    users = await UserRepository(session).all_clients()
    if not users:
        await message.answer("Клиентов пока нет.")
        return
    lines = [f"<b>Клиенты: {len(users)}</b>"]
    appointments = AppointmentRepository(session)
    for user in users:
        history = await appointments.user_appointments(user.id, active_only=False)
        username = f"@{user.username}" if user.username else "без username"
        lines.append(
            f"\n<b>{html.escape(user.full_name)}</b>\n"
            f"{html.escape(username)} · <code>{user.telegram_id}</code>\n"
            f"Телефон: {html.escape(user.phone or 'не указан')} · Записей: {len(history)}"
        )
    await message.answer("\n".join(lines))


@router.message(F.text == "📊 Статистика")
async def statistics(message: Message, session, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    repo = AppointmentRepository(session)
    stats = await repo.statistics()
    popular = await repo.popular_services()
    popular_text = "\n".join(f"• {html.escape(name)} — {count}" for name, count in popular) or "Пока нет данных"
    await message.answer(
        "<b>Статистика</b>\n\n"
        f"👥 Клиентов: {stats.get('clients', 0)}\n"
        f"📅 Всего записей: {stats.get('appointments', 0)}\n"
        f"🟡 Новых: {stats.get('status_pending', 0)}\n"
        f"🟢 Подтверждено: {stats.get('status_confirmed', 0)}\n"
        f"🔴 Отклонено: {stats.get('status_rejected', 0)}\n"
        f"⚪ Отменено: {stats.get('status_cancelled', 0)}\n\n"
        f"<b>Популярные услуги</b>\n{popular_text}"
    )


@router.message(F.text == "⚙️ Настройки")
async def settings_menu(message: Message, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        return
    await message.answer("Выберите текст, который хотите изменить:", reply_markup=settings_keyboard())


@router.callback_query(F.data.startswith("setting:"))
async def choose_setting(callback: CallbackQuery, state: FSMContext, session, settings: Settings) -> None:
    if not is_admin(callback.from_user.id, settings):
        await callback.answer("Недостаточно прав", show_alert=True)
        return
    key = callback.data.split(":", 1)[1]
    if key not in EDITABLE_SETTINGS:
        await callback.answer("Недоступная настройка", show_alert=True)
        return
    current = await SettingsRepository(session).get(key)
    await state.set_state(SettingsStates.value)
    await state.update_data(setting_key=key)
    await callback.message.answer(
        f"Текущее значение:\n<code>{html.escape(current)}</code>\n\nОтправьте новое значение."
    )
    await callback.answer()


@router.message(SettingsStates.value, F.text)
async def save_setting(message: Message, state: FSMContext, session, settings: Settings) -> None:
    if not is_admin(message.from_user.id, settings):
        await state.clear()
        return
    value = message.text.strip()
    if not 1 <= len(value) <= 2000:
        await message.answer("Значение должно содержать от 1 до 2000 символов.")
        return
    data = await state.get_data()
    key = data.get("setting_key")
    if key not in EDITABLE_SETTINGS:
        await state.clear()
        await message.answer("Настройка не найдена.")
        return
    await SettingsRepository(session).set(key, value)
    await state.clear()
    await message.answer("✅ Настройка сохранена.", reply_markup=admin_menu())
