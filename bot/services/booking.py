from __future__ import annotations

from datetime import date, datetime, time, timedelta

from bot.db.models import Appointment, AppointmentStatus
from bot.db.repositories import AppointmentRepository, SettingsRepository


class BookingError(Exception):
    pass


class SlotUnavailableError(BookingError):
    pass


class DuplicateBookingError(BookingError):
    pass


class BookingService:
    def __init__(self, appointments: AppointmentRepository, settings: SettingsRepository, slot_interval: int = 30):
        self.appointments = appointments
        self.settings = settings
        self.slot_interval = slot_interval

    async def available_slots(self, day: date) -> list[time]:
        hours = await self.settings.working_hour(day.weekday())
        if hours is None or hours.is_day_off:
            return []
        occupied = await self.appointments.occupied_times(day)
        current = datetime.combine(day, hours.opens_at)
        closes = datetime.combine(day, hours.closes_at)
        now = datetime.now()
        slots: list[time] = []
        while current + timedelta(minutes=self.slot_interval) <= closes:
            slot = current.time()
            if current > now and slot not in occupied:
                slots.append(slot)
            current += timedelta(minutes=self.slot_interval)
        return slots

    async def create(self, *, user_id: int, service_id: int, booking_date: date, booking_time: time,
                     customer_name: str, phone: str) -> Appointment:
        if booking_time not in await self.available_slots(booking_date):
            raise SlotUnavailableError("This time is no longer available")
        if await self.appointments.has_duplicate(user_id, service_id, booking_date, booking_time):
            raise DuplicateBookingError("Duplicate active appointment")
        return await self.appointments.create(
            user_id=user_id, service_id=service_id, booking_date=booking_date,
            booking_time=booking_time, customer_name=customer_name, phone=phone,
            status=AppointmentStatus.PENDING,
        )

    async def change_status(self, appointment: Appointment, status: AppointmentStatus) -> bool:
        transitions = {
            AppointmentStatus.PENDING: {AppointmentStatus.CONFIRMED, AppointmentStatus.REJECTED, AppointmentStatus.CANCELLED},
            AppointmentStatus.CONFIRMED: {AppointmentStatus.CANCELLED},
            AppointmentStatus.REJECTED: set(),
            AppointmentStatus.CANCELLED: set(),
        }
        if status not in transitions[appointment.status]:
            return False
        appointment.status = status
        return True

