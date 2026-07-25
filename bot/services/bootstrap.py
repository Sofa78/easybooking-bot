from datetime import time

from sqlalchemy import func, select

from bot.db.models import Service, Setting, WorkingHour


DEFAULT_SERVICES = [
    ("Консультация", "Первичная консультация специалиста", 60, "от 1 500 ₽", 500),
    ("Основная услуга", "Основная услуга компании", 60, "от 2 500 ₽", 1000),
    ("Экспресс-услуга", "Быстрый формат обслуживания", 30, "от 900 ₽", 300),
]

DEFAULT_SETTINGS = {
    "company_name": "EasyBooking",
    "about_text": "Мы ценим ваше время и работаем по предварительной записи.",
    "address": "г. Новосибирск, ул. Примерная, 1",
    "phone": "+7 (999) 000-00-00",
    "website": "https://example.com",
    "map_url": "https://yandex.ru/maps/",
    "about_photo_url": "",
    "working_hours_text": "Пн–Пт: 09:00–18:00, Сб–Вс: выходной",
}


async def seed_defaults(session) -> None:
    if not await session.scalar(select(func.count(Service.id))):
        session.add_all(
            Service(name=n, description=d, duration_minutes=m, price_text=p, prepayment_amount=amount)
            for n, d, m, p, amount in DEFAULT_SERVICES
        )
    for key, value in DEFAULT_SETTINGS.items():
        if await session.get(Setting, key) is None:
            session.add(Setting(key=key, value=value))
    for weekday in range(7):
        if await session.get(WorkingHour, weekday) is None:
            session.add(WorkingHour(
                weekday=weekday, opens_at=time(9), closes_at=time(18), is_day_off=weekday >= 5
            ))
    await session.commit()
