from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from google.oauth2 import service_account
from googleapiclient.discovery import build

from bot.config import Settings
from bot.db.models import Appointment


class GoogleCalendarService:
    SCOPES = ["https://www.googleapis.com/auth/calendar"]

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return bool(self.settings.google_calendar_id and self.settings.google_service_account_file)

    async def create_event(self, item: Appointment) -> str | None:
        if not self.enabled:
            return None
        starts = datetime.combine(item.booking_date, item.booking_time).replace(tzinfo=self.settings.timezone)
        ends = starts + timedelta(minutes=item.service.duration_minutes)
        body = {
            "summary": f"{item.service.name} — {item.customer_name}",
            "description": f"EasyBooking №{item.id}\nТелефон: {item.phone}",
            "start": {"dateTime": starts.isoformat(), "timeZone": str(self.settings.timezone)},
            "end": {"dateTime": ends.isoformat(), "timeZone": str(self.settings.timezone)},
        }

        def insert() -> str:
            credentials = service_account.Credentials.from_service_account_file(
                self.settings.google_service_account_file, scopes=self.SCOPES
            )
            api = build("calendar", "v3", credentials=credentials, cache_discovery=False)
            event = api.events().insert(calendarId=self.settings.google_calendar_id, body=body).execute()
            return event["id"]

        return await asyncio.to_thread(insert)

    async def delete_event(self, event_id: str | None) -> None:
        if not self.enabled or not event_id:
            return

        def delete() -> None:
            credentials = service_account.Credentials.from_service_account_file(
                self.settings.google_service_account_file, scopes=self.SCOPES
            )
            api = build("calendar", "v3", credentials=credentials, cache_discovery=False)
            api.events().delete(calendarId=self.settings.google_calendar_id, eventId=event_id).execute()

        await asyncio.to_thread(delete)
