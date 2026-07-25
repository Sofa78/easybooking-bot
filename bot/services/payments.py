from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass

import httpx
import stripe

from bot.config import Settings
from bot.db.models import Appointment


@dataclass(slots=True)
class PaymentLink:
    external_id: str
    url: str
    provider: str


class PaymentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return self.settings.prepayment_enabled and self.settings.payment_provider in {"yookassa", "stripe"}

    async def create(self, item: Appointment) -> PaymentLink | None:
        amount = item.service.prepayment_amount
        if not self.enabled or amount <= 0:
            return None
        if self.settings.payment_provider == "yookassa":
            return await self._create_yookassa(item, amount)
        return await self._create_stripe(item, amount)

    async def _create_yookassa(self, item: Appointment, amount: int) -> PaymentLink:
        payload = {
            "amount": {"value": f"{amount:.2f}", "currency": "RUB"},
            "capture": True,
            "confirmation": {
                "type": "redirect",
                "return_url": f"{self.settings.public_base_url}/payment/success",
            },
            "description": f"Предоплата записи №{item.id}",
            "metadata": {"appointment_id": str(item.id)},
        }
        headers = {"Idempotence-Key": str(uuid.uuid4())}
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                "https://api.yookassa.ru/v3/payments",
                json=payload,
                headers=headers,
                auth=(self.settings.yookassa_shop_id, self.settings.yookassa_secret_key),
            )
            response.raise_for_status()
            data = response.json()
        return PaymentLink(data["id"], data["confirmation"]["confirmation_url"], "yookassa")

    async def _create_stripe(self, item: Appointment, amount: int) -> PaymentLink:
        stripe.api_key = self.settings.stripe_secret_key

        def create_session():
            return stripe.checkout.Session.create(
                mode="payment",
                line_items=[{
                    "price_data": {
                        "currency": "rub",
                        "unit_amount": amount * 100,
                        "product_data": {"name": f"Предоплата: {item.service.name}"},
                    },
                    "quantity": 1,
                }],
                metadata={"appointment_id": str(item.id)},
                success_url=f"{self.settings.public_base_url}/payment/success",
                cancel_url=f"{self.settings.public_base_url}/payment/cancel",
            )

        session = await asyncio.to_thread(create_session)
        return PaymentLink(session.id, session.url, "stripe")
