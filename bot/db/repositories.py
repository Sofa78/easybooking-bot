from __future__ import annotations

from datetime import date, time

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from bot.db.models import Appointment, AppointmentStatus, Service, Setting, User, WorkingHour


class UserRepository:
    def __init__(self, session):
        self.session = session

    async def upsert(self, telegram_id: int, username: str | None, full_name: str, is_admin: bool) -> User:
        user = await self.session.scalar(select(User).where(User.telegram_id == telegram_id))
        if user is None:
            user = User(telegram_id=telegram_id, username=username, full_name=full_name, is_admin=is_admin)
            self.session.add(user)
        else:
            user.username = username
            user.full_name = full_name
            user.is_admin = is_admin
        await self.session.flush()
        return user

    async def by_telegram_id(self, telegram_id: int) -> User | None:
        return await self.session.scalar(select(User).where(User.telegram_id == telegram_id))

    async def all_clients(self, limit: int = 50) -> list[User]:
        result = await self.session.scalars(
            select(User).where(User.is_admin.is_(False)).order_by(User.created_at.desc()).limit(limit)
        )
        return list(result)


class ServiceRepository:
    def __init__(self, session):
        self.session = session

    async def active(self) -> list[Service]:
        return list(await self.session.scalars(select(Service).where(Service.is_active).order_by(Service.id)))

    async def by_id(self, service_id: int) -> Service | None:
        return await self.session.get(Service, service_id)


class AppointmentRepository:
    ACTIVE = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)

    def __init__(self, session):
        self.session = session

    async def create(self, **values) -> Appointment:
        appointment = Appointment(**values)
        self.session.add(appointment)
        await self.session.flush()
        return appointment

    async def by_id(self, appointment_id: int) -> Appointment | None:
        return await self.session.scalar(
            select(Appointment)
            .options(
                selectinload(Appointment.user), selectinload(Appointment.service),
                selectinload(Appointment.review),
            )
            .where(Appointment.id == appointment_id)
        )

    async def user_appointments(self, user_id: int, active_only: bool = True) -> list[Appointment]:
        query = select(Appointment).options(selectinload(Appointment.service)).where(Appointment.user_id == user_id)
        if active_only:
            query = query.where(Appointment.status.in_(self.ACTIVE))
        result = await self.session.scalars(query.order_by(Appointment.booking_date, Appointment.booking_time))
        return list(result)

    async def pending(self, limit: int = 50) -> list[Appointment]:
        result = await self.session.scalars(
            select(Appointment)
            .options(selectinload(Appointment.user), selectinload(Appointment.service))
            .where(Appointment.status == AppointmentStatus.PENDING)
            .order_by(Appointment.created_at)
            .limit(limit)
        )
        return list(result)

    async def all_recent(self, limit: int = 100) -> list[Appointment]:
        result = await self.session.scalars(
            select(Appointment)
            .options(selectinload(Appointment.user), selectinload(Appointment.service))
            .order_by(Appointment.booking_date.desc(), Appointment.booking_time.desc())
            .limit(limit)
        )
        return list(result)

    async def occupied_times(self, booking_date: date) -> set[time]:
        rows = await self.session.scalars(
            select(Appointment.booking_time).where(
                Appointment.booking_date == booking_date,
                Appointment.status.in_(self.ACTIVE),
            )
        )
        return set(rows)

    async def has_duplicate(self, user_id: int, service_id: int, booking_date: date, booking_time: time) -> bool:
        count = await self.session.scalar(
            select(func.count(Appointment.id)).where(
                Appointment.user_id == user_id,
                Appointment.service_id == service_id,
                Appointment.booking_date == booking_date,
                Appointment.booking_time == booking_time,
                Appointment.status.in_(self.ACTIVE),
            )
        )
        return bool(count)

    async def statistics(self) -> dict[str, int]:
        statuses = await self.session.execute(
            select(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status)
        )
        result = {f"status_{status.value}": count for status, count in statuses}
        result["appointments"] = sum(result.values())
        result["clients"] = int(await self.session.scalar(select(func.count(User.id)).where(User.is_admin.is_(False))) or 0)
        return result

    async def popular_services(self, limit: int = 5) -> list[tuple[str, int]]:
        rows = await self.session.execute(
            select(Service.name, func.count(Appointment.id).label("total"))
            .join(Appointment, Appointment.service_id == Service.id)
            .group_by(Service.id)
            .order_by(func.count(Appointment.id).desc())
            .limit(limit)
        )
        return [(name, total) for name, total in rows]


class SettingsRepository:
    def __init__(self, session):
        self.session = session

    async def get(self, key: str, default: str = "") -> str:
        item = await self.session.get(Setting, key)
        return item.value if item else default

    async def set(self, key: str, value: str) -> None:
        item = await self.session.get(Setting, key)
        if item:
            item.value = value
        else:
            self.session.add(Setting(key=key, value=value))

    async def working_hour(self, weekday: int) -> WorkingHour | None:
        return await self.session.get(WorkingHour, weekday)
