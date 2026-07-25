from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str
    admin_ids: frozenset[int]
    database_url: str
    log_level: str
    timezone: ZoneInfo
    booking_days_ahead: int
    slot_interval_minutes: int
    web_host: str
    web_port: int
    web_admin_username: str
    web_admin_password: str
    web_session_secret: str
    demo_mode: bool
    public_base_url: str
    payment_provider: str
    yookassa_shop_id: str
    yookassa_secret_key: str
    stripe_secret_key: str
    stripe_webhook_secret: str
    google_calendar_id: str
    google_service_account_file: str
    prepayment_enabled: bool

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> "Settings":
        load_dotenv(env_file)
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN is not configured. Copy .env.example to .env")

        raw_admins = os.getenv("ADMIN_IDS", "")
        try:
            admins = frozenset(int(value.strip()) for value in raw_admins.split(",") if value.strip())
        except ValueError as exc:
            raise RuntimeError("ADMIN_IDS must contain comma-separated Telegram IDs") from exc
        if not admins:
            raise RuntimeError("At least one ADMIN_IDS value is required")

        return cls(
            bot_token=token,
            admin_ids=admins,
            database_url=os.getenv("DATABASE_URL") or "sqlite+aiosqlite:///easybooking.db",
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            timezone=ZoneInfo(os.getenv("TIMEZONE", "Asia/Novosibirsk")),
            booking_days_ahead=max(1, int(os.getenv("BOOKING_DAYS_AHEAD", "30"))),
            slot_interval_minutes=max(5, int(os.getenv("SLOT_INTERVAL_MINUTES", "30"))),
            web_host=os.getenv("WEB_HOST", "127.0.0.1"),
            web_port=int(os.getenv("WEB_PORT", "8080")),
            web_admin_username=os.getenv("WEB_ADMIN_USERNAME", "admin"),
            web_admin_password=(
                os.getenv("ADMIN_PASSWORD")
                or os.getenv("WEB_ADMIN_PASSWORD")
                or "change-me"
            ),
            web_session_secret=(
                os.getenv("WEB_SESSION_SECRET")
                or os.getenv("ADMIN_PASSWORD")
                or os.getenv("WEB_ADMIN_PASSWORD")
                or "change-me"
            ),
            demo_mode=os.getenv("DEMO_MODE", "false").lower() in {"1", "true", "yes"},
            public_base_url=os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8080").rstrip("/"),
            payment_provider=os.getenv("PAYMENT_PROVIDER", "none").lower(),
            yookassa_shop_id=os.getenv("YOOKASSA_SHOP_ID", ""),
            yookassa_secret_key=os.getenv("YOOKASSA_SECRET_KEY", ""),
            stripe_secret_key=os.getenv("STRIPE_SECRET_KEY", ""),
            stripe_webhook_secret=os.getenv("STRIPE_WEBHOOK_SECRET", ""),
            google_calendar_id=os.getenv("GOOGLE_CALENDAR_ID", ""),
            google_service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", ""),
            prepayment_enabled=os.getenv("PREPAYMENT_ENABLED", "false").lower() in {"1", "true", "yes"},
        )
