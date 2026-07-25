from __future__ import annotations

from datetime import datetime, time, timedelta

from sqlalchemy import func, select

from bot.db.models import (
    Appointment, AppointmentStatus, PaymentStatus, Review, Service, User,
)


DEMO_CLIENTS = (
    ("Анна Смирнова", "+79990000001", "anna_demo"),
    ("Михаил Волков", "+79990000002", "mikhail_demo"),
    ("Елена Орлова", "+79990000003", "elena_demo"),
    ("Дмитрий Соколов", "+79990000004", "dmitry_demo"),
    ("Ольга Морозова", "+79990000005", "olga_demo"),
    ("Алексей Лебедев", "+79990000006", "alexey_demo"),
)


async def seed_demo_data(session, timezone) -> bool:
    """Add clearly synthetic records only to a database without appointments."""
    if await session.scalar(select(func.count(Appointment.id))):
        return False
    services = list(await session.scalars(select(Service).where(Service.is_active).order_by(Service.id)))
    if not services:
        return False

    users: list[User] = []
    for index, (name, phone, username) in enumerate(DEMO_CLIENTS, start=1):
        user = User(
            telegram_id=-10_000 - index,
            username=username,
            full_name=name,
            phone=phone,
            is_admin=False,
        )
        session.add(user)
        users.append(user)
    await session.flush()

    today = datetime.now(timezone).date()
    statuses = (
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CANCELLED,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.REJECTED,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.PENDING,
    )
    appointments: list[Appointment] = []
    for index in range(18):
        day_offset = (index % 7) - 5
        item = Appointment(
            user_id=users[index % len(users)].id,
            service_id=services[index % len(services)].id,
            booking_date=today + timedelta(days=day_offset),
            booking_time=time(10 + index % 7, 0 if index % 2 == 0 else 30),
            customer_name=users[index % len(users)].full_name,
            phone=users[index % len(users)].phone or "",
            status=statuses[index % len(statuses)],
            payment_status=PaymentStatus.PAID if index % 3 == 0 else PaymentStatus.NOT_REQUIRED,
            review_requested=day_offset < 0,
            reminder_day_sent=day_offset < 0,
            reminder_hour_sent=day_offset < 0,
        )
        session.add(item)
        appointments.append(item)
    await session.flush()

    review_texts = (
        "Очень удобно записываться, всё прошло вовремя.",
        "Приятный сервис и внимательный специалист.",
        "Всё понравилось, обязательно вернусь.",
        "Быстро, аккуратно и без ожидания.",
    )
    past_confirmed = [
        item for item in appointments
        if item.booking_date < today and item.status == AppointmentStatus.CONFIRMED
    ]
    for index, item in enumerate(past_confirmed[:4]):
        session.add(Review(
            appointment_id=item.id,
            rating=(5, 5, 4, 5)[index],
            comment=review_texts[index],
        ))
    await session.commit()
    return True
