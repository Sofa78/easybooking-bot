from __future__ import annotations

import html
import re

from bot.db.models import Appointment, AppointmentStatus, PaymentStatus


PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()-]{8,18}[0-9]$")
STATUS_LABELS = {
    AppointmentStatus.PENDING: "🟡 Ожидает подтверждения",
    AppointmentStatus.CONFIRMED: "🟢 Подтверждена",
    AppointmentStatus.REJECTED: "🔴 Отклонена",
    AppointmentStatus.CANCELLED: "⚪ Отменена",
}
PAYMENT_LABELS = {
    PaymentStatus.NOT_REQUIRED: "не требуется",
    PaymentStatus.PENDING: "ожидается",
    PaymentStatus.PAID: "оплачена",
    PaymentStatus.FAILED: "ошибка",
}


def normalize_phone(value: str) -> str | None:
    value = value.strip()
    if not PHONE_RE.fullmatch(value):
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return "+" + digits


def appointment_text(item: Appointment, include_client: bool = False) -> str:
    lines = [
        f"<b>Запись №{item.id}</b>",
        f"Услуга: {html.escape(item.service.name)}",
        f"Дата: {item.booking_date:%d.%m.%Y}",
        f"Время: {item.booking_time:%H:%M}",
        f"Статус: {STATUS_LABELS[item.status]}",
        f"Предоплата: {PAYMENT_LABELS[item.payment_status]}",
    ]
    if include_client:
        username = f"@{item.user.username}" if item.user.username else "не указан"
        lines.extend([
            f"Клиент: {html.escape(item.customer_name)}",
            f"Телефон: <code>{html.escape(item.phone)}</code>",
            f"Telegram: {html.escape(username)} · <code>{item.user.telegram_id}</code>",
        ])
    return "\n".join(lines)
