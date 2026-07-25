from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient

from bot.config import Settings
from bot.db.session import Database
from bot.services.bootstrap import seed_defaults
from bot.services.demo import seed_demo_data
from bot.web.app import create_web_app


class FakeBot:
    async def send_message(self, *args, **kwargs):
        return None


def make_settings(database_url: str) -> Settings:
    return Settings(
        bot_token="123456:TEST",
        admin_ids=frozenset({1}),
        database_url=database_url,
        log_level="INFO",
        timezone=ZoneInfo("UTC"),
        booking_days_ahead=30,
        slot_interval_minutes=30,
        web_host="127.0.0.1",
        web_port=8080,
        web_admin_username="admin",
        web_admin_password="test-password",
        web_session_secret="test-session-secret",
        demo_mode=True,
        public_base_url="http://test",
        payment_provider="none",
        yookassa_shop_id="",
        yookassa_secret_key="",
        stripe_secret_key="",
        stripe_webhook_secret="",
        google_calendar_id="",
        google_service_account_file="",
        prepayment_enabled=False,
    )


@pytest.mark.asyncio
async def test_login_and_admin_pages(tmp_path: Path):
    url = "sqlite+aiosqlite:///" + (tmp_path / "web.db").as_posix()
    settings = make_settings(url)
    database = Database(url)
    await database.create_schema()
    async with database.session() as session:
        await seed_defaults(session)
        assert await seed_demo_data(session, settings.timezone)
        assert not await seed_demo_data(session, settings.timezone)

    app = create_web_app(database, settings, FakeBot())
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", follow_redirects=False
    ) as client:
        protected = await client.get("/")
        assert protected.status_code == 303
        assert protected.headers["location"] == "/login"

        failed = await client.post("/login", data={"username": "admin", "password": "wrong"})
        assert failed.status_code == 401
        assert "Неверный логин или пароль" in failed.text

        logged_in = await client.post(
            "/login", data={"username": "admin", "password": "test-password"}
        )
        assert logged_in.status_code == 303
        assert logged_in.headers["location"] == "/"

        assert (await client.get("/")).status_code == 200
        assert (await client.get("/appointments")).status_code == 200
        reviews = await client.get("/reviews")
        assert reviews.status_code == 200
        assert "Очень удобно записываться" in reviews.text

        logged_out = await client.post("/logout")
        assert logged_out.status_code == 303

    await database.close()
