# EasyBooking Bot 2.0

Telegram-бот и веб-панель для автоматизации записи клиентов. Подходит салонам,
барбершопам, автосервисам, специалистам и другим компаниям, работающим по записи.

![Панель администратора](docs/dashboard.png)

## Возможности

- запись клиента через Telegram: услуга, дата, время, имя и телефон;
- свободные слоты, защита от повторных записей и отмена;
- подтверждение и отклонение заявок администратором;
- предоплата через ЮKassa или Stripe;
- синхронизация подтверждённых записей с Google Calendar;
- напоминания за сутки и за час;
- оценки и отзывы после посещения;
- защищённая адаптивная веб-панель;
- статистика, графики, популярные услуги и список заявок;
- SQLite, SQLAlchemy, aiogram 3, FastAPI и APScheduler.

## Быстрый запуск

Требуется Python 3.11 или новее.

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env

Заполните в `.env` как минимум:

    BOT_TOKEN=токен_из_BotFather
    ADMIN_IDS=ваш_Telegram_ID
    ADMIN_PASSWORD=длинный_уникальный_пароль

Добавьте строку `ADMIN_IDS=ваш_Telegram_ID`, чтобы включить административное меню
в Telegram. Остальные необязательные параметры описаны ниже и имеют безопасные
локальные значения по умолчанию.

Запуск:

    python run.py

Бот работает, пока открыто окно процесса. Панель доступна по адресу
`http://127.0.0.1:8080`. При первом открытии появится фирменная страница входа.

## Демо-данные

Для презентации используйте отдельную пустую базу. В `.env` временно задайте:

    DATABASE_URL=sqlite+aiosqlite:///demo.db
    DEMO_MODE=true

После запуска появятся 6 вымышленных клиентов, 18 записей и 4 отзыва. Графики и
популярные услуги заполнятся автоматически. Демо-данные добавляются только тогда,
когда в базе ещё нет записей. Никогда не включайте `DEMO_MODE` для рабочей базы.

Перед рабочим запуском верните:

    DATABASE_URL=sqlite+aiosqlite:///easybooking.db
    DEMO_MODE=false

## Платежи

Укажите публичный HTTPS-адрес сервера и выбранного провайдера:

    PUBLIC_BASE_URL=https://booking.example.com
    PREPAYMENT_ENABLED=true
    PAYMENT_PROVIDER=yookassa

Для ЮKassa заполните `YOOKASSA_SHOP_ID` и `YOOKASSA_SECRET_KEY`. Для Stripe —
`STRIPE_SECRET_KEY` и `STRIPE_WEBHOOK_SECRET`.

Webhook:

    https://ваш-домен/webhooks/yookassa
    https://ваш-домен/webhooks/stripe

Сумма предоплаты задаётся для каждой услуги в поле `prepayment_amount`.

## Google Calendar

Включите Google Calendar API, создайте сервисный аккаунт и предоставьте его email
доступ к нужному календарю. Затем заполните:

    GOOGLE_CALENDAR_ID=идентификатор_календаря
    GOOGLE_SERVICE_ACCOUNT_FILE=путь_к_json_ключу

JSON-ключ нельзя добавлять в Git или архив релиза.

## Проверка

    pip install -r requirements-dev.txt
    pytest
    python scripts/security_check.py

Автотесты проверяют правила бронирования, вход, выход, демо-данные и страницы
«Обзор», «Записи» и «Отзывы».

## Перед публикацией

- `DEMO_MODE=false` и используется рабочая база без демо-записей;
- заменён пароль панели;
- включён HTTPS;
- webhook проверены на тестовом платеже;
- `.env`, SQLite-базы и ключ Google отсутствуют в архиве;
- токен Telegram и платёжные ключи нигде не опубликованы;
- выполнены `pytest` и `python scripts/security_check.py`.

## Структура

    bot/db/           модели, сессии и репозитории
    bot/handlers/     Telegram-сценарии
    bot/services/     бронирование, платежи, календарь и уведомления
    bot/web/          веб-панель, вход и webhook
    tests/            автоматические проверки
    scripts/          проверка безопасности релиза

Для production рекомендуется PostgreSQL, Redis для FSM, Alembic для миграций,
reverse proxy с HTTPS и отдельный процесс-менеджер.
