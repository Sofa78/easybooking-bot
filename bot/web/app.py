from __future__ import annotations

import secrets
from datetime import date, timedelta

import httpx
import stripe
from aiogram import Bot
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from bot.config import Settings
from bot.db.models import Appointment, AppointmentStatus, PaymentStatus, Review, Service, User
from bot.db.session import Database
from bot.services.booking import BookingService
from bot.services.calendar import GoogleCalendarService
from bot.db.repositories import AppointmentRepository, SettingsRepository


def create_web_app(database: Database, settings: Settings, bot: Bot) -> FastAPI:
    app = FastAPI(title="EasyBooking Admin", docs_url=None, redoc_url=None)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.web_session_secret,
        session_cookie="easybooking_admin",
        same_site="strict",
        https_only=settings.public_base_url.startswith("https://"),
        max_age=8 * 60 * 60,
    )
    templates = Jinja2Templates(directory="bot/web/templates")
    app.mount("/static", StaticFiles(directory="bot/web/static"), name="static")
    def require_admin(request: Request) -> str:
        username = request.session.get("admin_username")
        if username != settings.web_admin_username:
            raise HTTPException(status_code=303, headers={"Location": "/login"})
        return username

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request):
        if request.session.get("admin_username") == settings.web_admin_username:
            return RedirectResponse("/", status_code=303)
        return templates.TemplateResponse(request, "login.html", {"error": None})

    @app.post("/login", response_class=HTMLResponse)
    async def login(request: Request, username: str = Form(), password: str = Form()):
        valid = (
            secrets.compare_digest(username, settings.web_admin_username)
            and secrets.compare_digest(password, settings.web_admin_password)
        )
        if not valid:
            return templates.TemplateResponse(
                request, "login.html", {"error": "Неверный логин или пароль"}, status_code=401
            )
        request.session.clear()
        request.session["admin_username"] = username
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request, _: str = Depends(require_admin)):
        async with database.session() as session:
            clients = int(await session.scalar(select(func.count(User.id)).where(User.is_admin.is_(False))) or 0)
            total = int(await session.scalar(select(func.count(Appointment.id))) or 0)
            pending = int(await session.scalar(select(func.count(Appointment.id)).where(
                Appointment.status == AppointmentStatus.PENDING
            )) or 0)
            paid = int(await session.scalar(select(func.count(Appointment.id)).where(
                Appointment.payment_status == PaymentStatus.PAID
            )) or 0)
            rating = float(await session.scalar(select(func.avg(Review.rating))) or 0)
            start = date.today() - timedelta(days=6)
            rows = await session.execute(
                select(Appointment.booking_date, func.count(Appointment.id))
                .where(Appointment.booking_date >= start)
                .group_by(Appointment.booking_date)
                .order_by(Appointment.booking_date)
            )
            daily_map = {day: count for day, count in rows}
            days = [start + timedelta(days=i) for i in range(7)]
            popular_rows = await session.execute(
                select(Service.name, func.count(Appointment.id))
                .join(Appointment, Appointment.service_id == Service.id)
                .group_by(Service.id)
                .order_by(func.count(Appointment.id).desc()).limit(5)
            )
            popular = list(popular_rows)
            recent = list(await session.scalars(
                select(Appointment)
                .options(selectinload(Appointment.user), selectinload(Appointment.service))
                .order_by(Appointment.created_at.desc()).limit(8)
            ))
        return templates.TemplateResponse(request, "dashboard.html", {
            "active": "dashboard",
            "stats": {"clients": clients, "total": total, "pending": pending, "paid": paid, "rating": rating},
            "chart_labels": [day.strftime("%d.%m") for day in days],
            "chart_values": [daily_map.get(day, 0) for day in days],
            "popular_labels": [row[0] for row in popular],
            "popular_values": [row[1] for row in popular],
            "recent": recent,
        })

    @app.get("/appointments", response_class=HTMLResponse)
    async def appointments(request: Request, _: str = Depends(require_admin)):
        async with database.session() as session:
            items = list(await session.scalars(
                select(Appointment)
                .options(selectinload(Appointment.user), selectinload(Appointment.service))
                .order_by(Appointment.booking_date.desc(), Appointment.booking_time.desc()).limit(250)
            ))
        return templates.TemplateResponse(request, "appointments.html", {
            "active": "appointments", "items": items,
        })

    @app.post("/appointments/{appointment_id}/status")
    async def update_status(
        appointment_id: int,
        value: AppointmentStatus = Form(),
        _: str = Depends(require_admin),
    ):
        async with database.session() as session:
            repository = AppointmentRepository(session)
            item = await repository.by_id(appointment_id)
            if not item:
                raise HTTPException(404)
            if value == AppointmentStatus.CONFIRMED and item.payment_status == PaymentStatus.PENDING:
                raise HTTPException(409, "Предоплата ещё не получена")
            changed = await BookingService(repository, SettingsRepository(session)).change_status(item, value)
            if not changed:
                raise HTTPException(409, "Недопустимая смена статуса")
            calendar = GoogleCalendarService(settings)
            if value == AppointmentStatus.CONFIRMED and not item.calendar_event_id:
                item.calendar_event_id = await calendar.create_event(item)
            elif value in {AppointmentStatus.REJECTED, AppointmentStatus.CANCELLED}:
                await calendar.delete_event(item.calendar_event_id)
                item.calendar_event_id = None
            await session.commit()
            try:
                await bot.send_message(
                    item.user.telegram_id,
                    f"Статус записи №{item.id} изменён: {value.value}.",
                )
            except Exception:
                pass
        return {"ok": True, "status": value.value}

    @app.get("/reviews", response_class=HTMLResponse)
    async def reviews(request: Request, _: str = Depends(require_admin)):
        async with database.session() as session:
            items = list(await session.scalars(
                select(Review)
                .options(
                    selectinload(Review.appointment).selectinload(Appointment.user),
                    selectinload(Review.appointment).selectinload(Appointment.service),
                )
                .order_by(Review.created_at.desc())
            ))
        return templates.TemplateResponse(request, "reviews.html", {"active": "reviews", "items": items})

    @app.get("/payment/success", response_class=HTMLResponse)
    async def payment_success(request: Request):
        return templates.TemplateResponse(request, "payment.html", {
            "title": "Оплата принята",
            "message": "Можно вернуться в Telegram. Статус обновится автоматически.",
        })

    @app.get("/payment/cancel", response_class=HTMLResponse)
    async def payment_cancel(request: Request):
        return templates.TemplateResponse(request, "payment.html", {
            "title": "Оплата не завершена", "message": "Вернитесь в Telegram и попробуйте ещё раз.",
        })

    async def mark_paid(external_id: str) -> None:
        async with database.session() as session:
            item = await session.scalar(
                select(Appointment)
                .options(selectinload(Appointment.user))
                .where(Appointment.payment_external_id == external_id)
            )
            if item and item.payment_status != PaymentStatus.PAID:
                item.payment_status = PaymentStatus.PAID
                await session.commit()
                try:
                    await bot.send_message(
                        item.user.telegram_id,
                        f"💳 Предоплата по записи №{item.id} получена. Ожидайте подтверждения администратора.",
                    )
                except Exception:
                    pass

    @app.post("/webhooks/yookassa")
    async def yookassa_webhook(request: Request):
        payload = await request.json()
        external_id = payload.get("object", {}).get("id", "")
        if not external_id:
            raise HTTPException(400)
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                f"https://api.yookassa.ru/v3/payments/{external_id}",
                auth=(settings.yookassa_shop_id, settings.yookassa_secret_key),
            )
            response.raise_for_status()
            verified = response.json()
        if verified.get("status") == "succeeded" and verified.get("paid"):
            await mark_paid(external_id)
        return {"ok": True}

    @app.post("/webhooks/stripe")
    async def stripe_webhook(request: Request):
        payload = await request.body()
        signature = request.headers.get("stripe-signature", "")
        try:
            event = stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
        except (ValueError, stripe.SignatureVerificationError) as exc:
            raise HTTPException(400, "Invalid webhook") from exc
        if event["type"] == "checkout.session.completed":
            await mark_paid(event["data"]["object"]["id"])
        return {"ok": True}

    return app
