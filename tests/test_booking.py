from datetime import date, time

import pytest

from bot.db.models import AppointmentStatus, WorkingHour
from bot.services.booking import BookingService


class FakeAppointments:
    async def occupied_times(self, day):
        return {time(10, 0)}


class FakeSettings:
    async def working_hour(self, weekday):
        return WorkingHour(weekday=weekday, opens_at=time(9), closes_at=time(11), is_day_off=False)


@pytest.mark.asyncio
async def test_available_slots_excludes_occupied():
    service = BookingService(FakeAppointments(), FakeSettings(), slot_interval=30)
    slots = await service.available_slots(date(2099, 1, 1))
    assert slots == [time(9), time(9, 30), time(10, 30)]


@pytest.mark.asyncio
async def test_status_transitions():
    appointment = type("Appointment", (), {"status": AppointmentStatus.PENDING})()
    service = BookingService(None, None)
    assert await service.change_status(appointment, AppointmentStatus.CONFIRMED)
    assert not await service.change_status(appointment, AppointmentStatus.REJECTED)
    assert await service.change_status(appointment, AppointmentStatus.CANCELLED)
