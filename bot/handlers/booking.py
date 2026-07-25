from __future__ import annotations

import html
from datetime import date, datetime, time, timedelta

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.config import Settings
from bot.db.models import AppointmentStatus, PaymentStatus, Review
from bot.db.repositories import AppointmentRepository, ServiceRepository, SettingsRepository, UserRepository
from bot.keyboards.common import main_menu, phone_keyboard
from bot.keyboards.inline import (
    admin_appointment_keyboard, cancel_appointment_keyboard, confirm_keyboard,
    dates_keyboard, services_keyboard, times_keyboard,
)
from bot.services.booking import BookingService, DuplicateBookingError, SlotUnavailableError
from bot.services.calendar import GoogleCalendarService
from bot.services.payments import PaymentService
from bot.states import BookingStates, ReviewStates
from bot.utils import appointment_text, normalize_phone


router = Router(name="booking")


@router.message(F.text == "📅 Записаться")
async def begin_booking(message: Message, state: FSMContext, session) -> None:
    services = await ServiceRepository(session).active()
    if not services:
        await message.answer("Сейчас нет доступных услуг. Пожалуйста, попробуйте позже.")
        return
    await state.clear()
    await state.set_state(BookingStates.service)
    await message.answer("<b>Шаг 1 из 5.</b> Выберите услугу:", reply_markup=services_keyboard(services))


@router.callback_query(BookingStates.service, F.data.startswith("book_service:"))
async def choose_service(callback: CallbackQuery, state: FSMContext, session, settings: Settings) -> None:
    service_id = int(callback.data.split(":")[1])
    service = await ServiceRepository(session).by_id(service_id)
    if not service or not service.is_active:
        await callback.answer("Услуга больше недоступна", show_alert=True)
        return
    await state.update_data(service_id=service.id, service_name=service.name)
    today = datetime.now(settings.timezone).date()
    days = [today + timedelta(days=i) for i in range(settings.booking_days_ahead)]
    await state.set_state(BookingStates.date)
    await callback.message.edit_text(
        f"<b>Шаг 2 из 5.</b> Выберите дату для услуги «{html.escape(service.name)}»:",
        reply_markup=dates_keyboard(days),
    )
    await callback.answer()


@router.callback_query(BookingStates.date, F.data.startswith("book_date:"))
async def choose_date(callback: CallbackQuery, state: FSMContext, session, settings: Settings) -> None:
    selected = date.fromisoformat(callback.data.split(":")[1])
    service = BookingService(AppointmentRepository(session), SettingsRepository(session), settings.slot_interval_minutes)
    slots = await service.available_slots(selected)
    if not slots:
        await callback.answer("На эту дату свободного времени нет", show_alert=True)
        return
    await state.update_data(booking_date=selected.isoformat())
    await state.set_state(BookingStates.time)
    await callback.message.edit_text(
        f"<b>Шаг 3 из 5.</b> Выберите время на {selected:%d.%m.%Y}:",
        reply_markup=times_keyboard(slots),
    )
    await callback.answer()


@router.callback_query(BookingStates.time, F.data.startswith("book_time:"))
async def choose_time(callback: CallbackQuery, state: FSMContext) -> None:
    selected = callback.data.split(":", 1)[1]
    await state.update_data(booking_time=selected)
    await state.set_state(BookingStates.name)
    await callback.message.edit_text("<b>Шаг 4 из 5.</b> Как к вам обращаться?")
    await callback.answer()


@router.message(BookingStates.name, F.text)
async def enter_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not 2 <= len(name) <= 120:
        await message.answer("Введите имя длиной от 2 до 120 символов.")
        return
    await state.update_data(customer_name=name)
    await state.set_state(BookingStates.phone)
    await message.answer(
        "<b>Шаг 5 из 5.</b> Отправьте номер кнопкой ниже или введите его вручную:",
        reply_markup=phone_keyboard(),
    )


@router.message(BookingStates.phone, F.contact)
async def enter_contact(message: Message, state: FSMContext) -> None:
    if message.contact.user_id and message.contact.user_id != message.from_user.id:
        await message.answer("Пожалуйста, отправьте свой номер телефона.")
        return
    await accept_phone(message, state, message.contact.phone_number)


@router.message(BookingStates.phone, F.text)
async def enter_phone(message: Message, state: FSMContext) -> None:
    await accept_phone(message, state, message.text)


async def accept_phone(message: Message, state: FSMContext, raw_phone: str) -> None:
    phone = normalize_phone(raw_phone)
    if not phone:
        await message.answer("Номер выглядит неверно. Пример: +7 999 123-45-67")
        return
    await state.update_data(phone=phone)
    data = await state.get_data()
    await state.set_state(BookingStates.confirmation)
    await message.answer(
        "<b>Проверьте данные</b>\n\n"
        f"Услуга: {html.escape(data['service_name'])}\n"
        f"Дата: {date.fromisoformat(data['booking_date']):%d.%m.%Y}\n"
        f"Время: {data['booking_time']}\n"
        f"Имя: {html.escape(data['customer_name'])}\n"
        f"Телефон: <code>{html.escape(phone)}</code>",
        reply_markup=confirm_keyboard(),
    )


@router.callback_query(F.data == "book_abort")
async def abort_booking(callback: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    await state.clear()
    await callback.message.edit_text("Запись отменена.")
    await callback.message.answer("Главное меню", reply_markup=main_menu(callback.from_user.id in settings.admin_ids))
    await callback.answer()


@router.callback_query(BookingStates.confirmation, F.data == "book_confirm")
async def confirm_booking(callback: CallbackQuery, state: FSMContext, session, settings: Settings, bot: Bot) -> None:
    data = await state.get_data()
    user = await UserRepository(session).by_telegram_id(callback.from_user.id)
    if user is None:
        user = await UserRepository(session).upsert(
            callback.from_user.id, callback.from_user.username, callback.from_user.full_name,
            callback.from_user.id in settings.admin_ids,
        )
    service = BookingService(AppointmentRepository(session), SettingsRepository(session), settings.slot_interval_minutes)
    try:
        item = await service.create(
            user_id=user.id, service_id=data["service_id"],
            booking_date=date.fromisoformat(data["booking_date"]),
            booking_time=time.fromisoformat(data["booking_time"]),
            customer_name=data["customer_name"], phone=data["phone"],
        )
        user.phone = data["phone"]
        await session.flush()
        item = await AppointmentRepository(session).by_id(item.id)
    except (SlotUnavailableError, DuplicateBookingError):
        await state.clear()
        await callback.message.edit_text(
            "К сожалению, этот слот уже занят. Начните запись заново и выберите другое время."
        )
        await callback.answer("Время уже недоступно", show_alert=True)
        return

    payment_link = None
    try:
        payment_link = await PaymentService(settings).create(item)
    except Exception:
        payment_link = None
    if payment_link:
        item.payment_status = PaymentStatus.PENDING
        item.payment_provider = payment_link.provider
        item.payment_external_id = payment_link.external_id
        payment_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="💳 Внести предоплату", url=payment_link.url)
        ]])
    else:
        item.payment_status = PaymentStatus.NOT_REQUIRED
        payment_keyboard = None
    await state.clear()
    await callback.message.edit_text(
        "✅ <b>Спасибо!</b>\n\nВаша заявка отправлена администратору. "
        + ("Для завершения нажмите кнопку предоплаты ниже." if payment_link else
           "Уведомление придёт после подтверждения."),
        reply_markup=payment_keyboard,
    )
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(
                admin_id, "📥 <b>Новая заявка</b>\n\n" + appointment_text(item, include_client=True),
                reply_markup=admin_appointment_keyboard(item.id),
            )
        except Exception:
            pass
    await callback.answer()


@router.callback_query(F.data.startswith("review:"))
async def rate_appointment(callback: CallbackQuery, state: FSMContext, session) -> None:
    _, appointment_raw, rating_raw = callback.data.split(":")
    item = await AppointmentRepository(session).by_id(int(appointment_raw))
    if not item or item.user.telegram_id != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if item.review:
        await callback.answer("Вы уже оставили отзыв", show_alert=True)
        return
    rating = int(rating_raw)
    if rating not in range(1, 6):
        await callback.answer("Некорректная оценка", show_alert=True)
        return
    await state.set_state(ReviewStates.comment)
    await state.update_data(review_appointment_id=item.id, review_rating=rating)
    await callback.message.edit_text(
        f"Спасибо за оценку {rating} ⭐\n\nНапишите короткий комментарий или отправьте «Пропустить»."
    )
    await callback.answer()


@router.message(ReviewStates.comment, F.text)
async def save_review(message: Message, state: FSMContext, session) -> None:
    data = await state.get_data()
    item = await AppointmentRepository(session).by_id(data["review_appointment_id"])
    if not item or item.user.telegram_id != message.from_user.id or item.review:
        await state.clear()
        await message.answer("Не удалось сохранить отзыв.")
        return
    comment = "" if message.text.casefold() == "пропустить" else message.text.strip()[:2000]
    session.add(Review(appointment_id=item.id, rating=data["review_rating"], comment=comment))
    await state.clear()
    await message.answer("⭐ Спасибо! Ваш отзыв сохранён.")


@router.message(F.text == "👤 Мои записи")
async def my_appointments(message: Message, session) -> None:
    user = await UserRepository(session).by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("У вас пока нет записей.")
        return
    items = await AppointmentRepository(session).user_appointments(user.id)
    if not items:
        await message.answer("У вас нет активных записей.")
        return
    await message.answer("<b>Ваши активные записи</b>")
    for item in items:
        await message.answer(appointment_text(item), reply_markup=cancel_appointment_keyboard(item.id))


@router.callback_query(F.data.startswith("user_cancel:"))
async def cancel_appointment(callback: CallbackQuery, session, settings: Settings, bot: Bot) -> None:
    appointment_id = int(callback.data.split(":")[1])
    repo = AppointmentRepository(session)
    item = await repo.by_id(appointment_id)
    if not item or item.user.telegram_id != callback.from_user.id:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    if not await BookingService(repo, SettingsRepository(session)).change_status(item, AppointmentStatus.CANCELLED):
        await callback.answer("Эту запись уже нельзя отменить", show_alert=True)
        return
    try:
        await GoogleCalendarService(settings).delete_event(item.calendar_event_id)
        item.calendar_event_id = None
    except Exception:
        pass
    await callback.message.edit_text(appointment_text(item))
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(admin_id, "⚠️ Клиент отменил запись:\n\n" + appointment_text(item, True))
        except Exception:
            pass
    await callback.answer("Запись отменена")
