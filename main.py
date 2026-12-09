
import asyncio
import hashlib
import hmac
import json
import os
import random
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    FSInputFile,
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME")

if not TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN")
if not DATABASE_URL:
    raise RuntimeError("Не найден DATABASE_URL")
if not HOST:
    raise RuntimeError("Не найден адрес Render")

parts = urlsplit(DATABASE_URL)
query = [
    (key, value)
    for key, value in parse_qsl(parts.query)
    if key != "channel_binding"
]
DATABASE_URL = urlunsplit(
    (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
)

bot = Bot(token=TOKEN)
dp = Dispatcher()
db_pool = None

WEBHOOK_PATH = "/webhook"
WEBHOOK_URL = f"https://{HOST}{WEBHOOK_PATH}"
WELCOME_IMAGE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "welcome.png",
)
ALLOWED_ORIGINS = {
    "https://kirillobuhob4-hue.github.io",
    f"https://{HOST}",
    "https://web.telegram.org",
}

gifts = {
    "1": ("🌹 Роза", 50),
    "2": ("🎁 Подарок", 100),
    "3": ("💎 Алмаз", 200),
    "4": ("🚀 Ракета", 400),
    "5": ("🏆 Кубок", 500),
}


CASE_CATALOG = {
    "ordinary": {
        "name": "Обычный кейс",
        "price": 20,
        "drops": [
            {"name": "🧸 Мишка", "weight": 12, "value": 5, "rarity": "common"},
            {"name": "🌷 Букет", "weight": 10, "value": 8, "rarity": "common"},
            {"name": "❤️ Сердце", "weight": 10, "value": 10, "rarity": "common"},
            {"name": "🎂 Торт", "weight": 9, "value": 12, "rarity": "common"},
            {"name": "🦄 Единорог", "weight": 8, "value": 20, "rarity": "common"},
            {"name": "🎀 Бантик", "weight": 8, "value": 7, "rarity": "common"},
            {"name": "💍 Кольцо", "weight": 7, "value": 25, "rarity": "rare"},
            {"name": "🐉 Дракон", "weight": 7, "value": 30, "rarity": "rare"},
            {"name": "🌈 Радуга", "weight": 6, "value": 15, "rarity": "common"},
            {"name": "🦋 Бабочка", "weight": 6, "value": 9, "rarity": "common"},
            {"name": "⚡ Молния", "weight": 5, "value": 18, "rarity": "rare"},
            {"name": "🌙 Луна", "weight": 4, "value": 22, "rarity": "rare"},
            {"name": "☀️ Солнце", "weight": 3, "value": 24, "rarity": "rare"},
            {"name": "🪄 Волшебная палочка", "weight": 3, "value": 28, "rarity": "rare"},
            {"name": "🏎️ Гонка", "weight": 2, "value": 30, "rarity": "rare"},
        ],
    },
    "rare": {
        "name": "Редкий кейс",
        "price": 50,
        "drops": [
            {"name": "💎 Алмаз", "weight": 18, "value": 45, "rarity": "rare"},
            {"name": "🚀 Ракета", "weight": 16, "value": 40, "rarity": "rare"},
            {"name": "🏆 Кубок", "weight": 14, "value": 55, "rarity": "rare"},
            {"name": "👑 Корона", "weight": 12, "value": 75, "rarity": "mythic"},
            {"name": "🪐 Планета", "weight": 10, "value": 60, "rarity": "rare"},
            {"name": "🔮 Кристалл", "weight": 9, "value": 80, "rarity": "mythic"},
            {"name": "🪽 Крылья", "weight": 8, "value": 90, "rarity": "mythic"},
            {"name": "🐲 Золотой дракон", "weight": 6, "value": 120, "rarity": "legendary"},
            {"name": "💠 Сапфир", "weight": 4, "value": 150, "rarity": "legendary"},
            {"name": "🦚 Павлин", "weight": 3, "value": 180, "rarity": "legendary"},
        ],
    },
    "elite": {
        "name": "Элитный кейс",
        "price": 100,
        "drops": [
            {"name": "🌟 Звезда", "weight": 20, "value": 80, "rarity": "mythic"},
            {"name": "💫 Комета", "weight": 17, "value": 100, "rarity": "mythic"},
            {"name": "🏰 Замок", "weight": 15, "value": 130, "rarity": "mythic"},
            {"name": "🐉 Древний дракон", "weight": 13, "value": 180, "rarity": "legendary"},
            {"name": "💎 Королевский алмаз", "weight": 12, "value": 220, "rarity": "legendary"},
            {"name": "👑 Золотая корона", "weight": 10, "value": 250, "rarity": "legendary"},
            {"name": "🦅 Феникс", "weight": 8, "value": 300, "rarity": "legendary"},
            {"name": "🌌 Галактика", "weight": 5, "value": 500, "rarity": "legendary"},
        ],
    },
    "ultra": {
        "name": "ULTRA CASE",
        "price": 1000,
        "drops": [
            {"name": "🪬 Амулет вечности", "weight": 30, "value": 500, "rarity": "common"},
            {"name": "💜 Сердце галактики", "weight": 25, "value": 700, "rarity": "common"},
            {"name": "🐲 Космический дракон", "weight": 18, "value": 900, "rarity": "rare"},
            {"name": "👑 Императорская корона", "weight": 12, "value": 1200, "rarity": "rare"},
            {"name": "🌠 Звёздный феникс", "weight": 8, "value": 1500, "rarity": "mythic"},
            {"name": "🌌 Вселенная", "weight": 5, "value": 3000, "rarity": "mythic"},
            {"name": "💠 Абсолютный алмаз", "weight": 1, "value": 5000, "rarity": "ultra"},
            {"name": "🏆 Артефакт богов", "weight": 1, "value": 8000, "rarity": "ultra"},
        ],
    },
}

menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🎁 Магазин"),
         KeyboardButton(text="📦 Мой инвентарь")],
        [KeyboardButton(text="💰 Баланс"),
         KeyboardButton(text="💸 Продать подарок")],
        [KeyboardButton(text="📈 Рынок")],
    ],
    resize_keyboard=True,
)


# ---------------- DATABASE ----------------

async def init_db():
    global db_pool

    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=5,
        command_timeout=30,
    )

    async with db_pool.acquire() as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 1000
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                gift_name TEXT NOT NULL,
                buy_price INTEGER NOT NULL
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS daily_rewards (
                user_id BIGINT PRIMARY KEY,
                claimed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS market_listings (
                id BIGSERIAL PRIMARY KEY,
                seller_id BIGINT NOT NULL,
                gift_name TEXT NOT NULL,
                price INTEGER NOT NULL CHECK (price > 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        await db.execute("""
            CREATE INDEX IF NOT EXISTS inventory_user_idx
            ON inventory(user_id)
        """)

        await db.execute("""
            CREATE INDEX IF NOT EXISTS market_active_idx
            ON market_listings(created_at DESC)
        """)


async def ensure_user(db, user_id: int):
    await db.execute(
        """
        INSERT INTO users (user_id)
        VALUES ($1)
        ON CONFLICT (user_id) DO NOTHING
        """,
        user_id,
    )


# ---------------- TELEGRAM AUTH ----------------

def verify_telegram_init_data(init_data: str):
    if not init_data or len(init_data) > 10000:
        raise web.HTTPUnauthorized(text="Нет данных Telegram")

    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = values.pop("hash", None)

        if not received_hash:
            raise ValueError("Нет hash")

        auth_date = int(values.get("auth_date", "0"))
        now = int(time.time())

        if auth_date > now + 60 or now - auth_date > 86400:
            raise ValueError("Данные Telegram устарели")

        data_check_string = "\n".join(
            f"{key}={value}"
            for key, value in sorted(values.items())
        )

        secret_key = hmac.new(
            b"WebAppData",
            TOKEN.encode(),
            hashlib.sha256,
        ).digest()

        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            raise ValueError("Неверная подпись")

        user_data = json.loads(values["user"])
        user_id = int(user_data["id"])

        if user_id <= 0:
            raise ValueError("Неверный ID")

        return {
            "id": user_id,
            "first_name": user_data.get("first_name", ""),
            "username": user_data.get("username", ""),
        }

    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise web.HTTPUnauthorized(text="Не удалось проверить Telegram")


async def get_api_user(request):
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    return verify_telegram_init_data(init_data)


# ---------------- CORS ----------------

@web.middleware
async def cors_middleware(request, handler):
    origin = request.headers.get("Origin")

    if request.method == "OPTIONS":
        response = web.Response(status=204)
    else:
        response = await handler(request)

    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, X-Telegram-Init-Data"
        )
        response.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, DELETE, OPTIONS"
        )

    return response


def json_ok(**data):
    return web.json_response({"ok": True, **data})


async def read_json(request):
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (json.JSONDecodeError, ValueError):
        raise web.HTTPBadRequest(text="Некорректный JSON")


# ---------------- API: PROFILE ----------------

async def api_health(request):
    return json_ok(service="StarsTon Gift Market API")

async def api_reset(request):
    user = await get_api_user(request)

    async with db_pool.acquire() as db:
        async with db.transaction():
            await ensure_user(db, user["id"])

            await db.execute(
                "DELETE FROM inventory WHERE user_id = $1",
                user["id"],
            )

            await db.execute(
                """
                UPDATE users
                SET balance = 1000
                WHERE user_id = $1
                """,
                user["id"],
            )

    return json_ok(
        success=True,
        balance=1000,
        inventory_count=0,
        message="Прогресс сброшен",
    )
async def api_profile(request):
    user = await get_api_user(request)

    async with db_pool.acquire() as db:
        await ensure_user(db, user["id"])

        balance = await db.fetchval(
            "SELECT balance FROM users WHERE user_id = $1",
            user["id"],
        )
        count = await db.fetchval(
            "SELECT COUNT(*) FROM inventory WHERE user_id = $1",
            user["id"],
        )

    return json_ok(
        user={
            "id": user["id"],
            "first_name": user["first_name"],
            "username": user["username"],
        },
        balance=balance,
        inventory_count=count,
    )

# ---------------- API: INVENTORY ----------------

async def api_inventory(request):
    user = await get_api_user(request)

    async with db_pool.acquire() as db:
        await ensure_user(db, user["id"])
        rows = await db.fetch(
            """
            SELECT id, gift_name, buy_price
            FROM inventory
            WHERE user_id = $1
            ORDER BY id DESC
            """,
            user["id"],
        )

    items = [
        {
            "id": row["id"],
            "name": row["gift_name"],
            "price": row["buy_price"],
            "buy_price": row["buy_price"],
            "rarity": "ordinary",
        }
        for row in rows
    ]

    return json_ok(items=items)

# ---------------- API: CASES ----------------

async def api_cases(request):
    result = []

    for case_id, case in CASE_CATALOG.items():
        result.append({
            "id": case_id,
            "name": case["name"],
            "price": case["price"],
        })

    return json_ok(cases=result)


async def api_open_case(request):
    user = await get_api_user(request)
    data = await read_json(request)

    case_id = str(data.get("case_id", ""))
    case = CASE_CATALOG.get(case_id)

    if not case:
        raise web.HTTPBadRequest(text="Неизвестный кейс")

    prize = random.choices(
        case["drops"],
        weights=[drop["weight"] for drop in case["drops"]],
        k=1,
    )[0]

    async with db_pool.acquire() as db:
        async with db.transaction():
            await ensure_user(db, user["id"])

            balance = await db.fetchval(
                """
                SELECT balance FROM users
                WHERE user_id = $1
                FOR UPDATE
                """,
                user["id"],
            )

            if balance < case["price"]:
                raise web.HTTPBadRequest(text="Недостаточно Stars")

            await db.execute(
                """
                UPDATE users
                SET balance = balance - $1
                WHERE user_id = $2
                """,
                case["price"],
                user["id"],
            )

            item_id = await db.fetchval(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                user["id"],
                prize["name"],
                prize["value"],
            )

            new_balance = balance - case["price"]
print(
    f"CASE OPEN: user={user['id']}, "
    f"old_balance={balance}, "
    f"new_balance={new_balance}"
)
    return json_ok(
    gift={
        "id": item_id,
        "name": prize["name"],
        "value": prize["value"],
        "price": prize["value"],
        "rarity": prize["rarity"],
    },
    balance=new_balance,
    case_id=case_id,
)

# ---------------- API: DAILY REWARD ----------------

async def api_daily_claim(request):
    user = await get_api_user(request)

    prize = random.choice(list(gifts.values()))

    async with db_pool.acquire() as db:
        async with db.transaction():
            await ensure_user(db, user["id"])

            # Атомарная проверка: награду нельзя получить повторно раньше 24 часов.
            claimed = await db.fetchval(
                """
                INSERT INTO daily_rewards (user_id, claimed_at)
                VALUES ($1, NOW())
                ON CONFLICT (user_id)
                DO UPDATE SET claimed_at = NOW()
                WHERE daily_rewards.claimed_at
                    <= NOW() - INTERVAL '24 hours'
                RETURNING user_id
                """,
                user["id"],
            )

            if claimed is None:
                raise web.HTTPBadRequest(
                    text="Награда уже получена. Попробуй позже."
                )

            item_id = await db.fetchval(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                user["id"],
                prize[0],
                prize[1],
            )

    return json_ok(
        gift={"id": item_id, "name": prize[0], "value": prize[1]}
    )


# ---------------- API: SELL FROM INVENTORY ----------------

async def api_sell_item(request):
    user = await get_api_user(request)

    try:
        item_id = int(request.match_info["item_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Неверный ID подарка")

    async with db_pool.acquire() as db:
        async with db.transaction():
            item = await db.fetchrow(
                """
                SELECT id, gift_name, buy_price
                FROM inventory
                WHERE id = $1 AND user_id = $2
                FOR UPDATE
                """,
                item_id,
                user["id"],
            )

            if not item:
                raise web.HTTPNotFound(text="Подарок не найден")

            sell_price = max(1, int(item["buy_price"] * 0.8))

            await db.execute(
                "DELETE FROM inventory WHERE id = $1",
                item_id,
            )

            await ensure_user(db, user["id"])

            balance = await db.fetchval(
                """
                UPDATE users
                SET balance = balance + $1
                WHERE user_id = $2
                RETURNING balance
                """,
                sell_price,
                user["id"],
            )

    return json_ok(
        sold={
            "id": item_id,
            "name": item["gift_name"],
            "price": sell_price,
        },
        balance=balance,
    )


# ---------------- API: MARKET ----------------

async def api_market(request):
    user = await get_api_user(request)

    async with db_pool.acquire() as db:
        rows = await db.fetch(
            """
            SELECT id, seller_id, gift_name, price, created_at
            FROM market_listings
            ORDER BY created_at DESC
            LIMIT 100
            """
        )

    listings = [
        {
            "id": row["id"],
            "seller_id": row["seller_id"],
            "gift_name": row["gift_name"],
            "price": row["price"],
            "mine": row["seller_id"] == user["id"],
        }
        for row in rows
    ]

    return json_ok(listings=listings)


async def api_create_listing(request):
    user = await get_api_user(request)
    data = await read_json(request)

    try:
        item_id = int(data.get("item_id"))
        price = int(data.get("price"))
    except (ValueError, TypeError):
        raise web.HTTPBadRequest(text="Проверь ID подарка и цену")

    if price < 1 or price > 1000000:
        raise web.HTTPBadRequest(text="Недопустимая цена")

    async with db_pool.acquire() as db:
        async with db.transaction():
            item = await db.fetchrow(
                """
                SELECT id, gift_name
                FROM inventory
                WHERE id = $1 AND user_id = $2
                FOR UPDATE
                """,
                item_id,
                user["id"],
            )

            if not item:
                raise web.HTTPNotFound(text="Подарок не найден")

            await db.execute(
                "DELETE FROM inventory WHERE id = $1",
                item_id,
            )

            listing_id = await db.fetchval(
                """
                INSERT INTO market_listings
                    (seller_id, gift_name, price)
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                user["id"],
                item["gift_name"],
                price,
            )

    return json_ok(
        listing={
            "id": listing_id,
            "gift_name": item["gift_name"],
            "price": price,
        }
    )


async def api_buy_listing(request):
    user = await get_api_user(request)

    try:
        listing_id = int(request.match_info["listing_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Неверный ID объявления")

    async with db_pool.acquire() as db:
        async with db.transaction():
            listing = await db.fetchrow(
                """
                SELECT id, seller_id, gift_name, price
                FROM market_listings
                WHERE id = $1
                FOR UPDATE
                """,
                listing_id,
            )

            if not listing:
                raise web.HTTPNotFound(text="Объявление уже недоступно")

            if listing["seller_id"] == user["id"]:
                raise web.HTTPBadRequest(
                    text="Нельзя купить собственное объявление"
                )

            await ensure_user(db, user["id"])
            await ensure_user(db, listing["seller_id"])

            buyer_balance = await db.fetchval(
                """
                SELECT balance FROM users
                WHERE user_id = $1
                FOR UPDATE
                """,
                user["id"],
            )

            if buyer_balance < listing["price"]:
                raise web.HTTPBadRequest(text="Недостаточно Stars")

            await db.execute(
                """
                UPDATE users
                SET balance = balance - $1
                WHERE user_id = $2
                """,
                listing["price"],
                user["id"],
            )

            await db.execute(
                """
                UPDATE users
                SET balance = balance + $1
                WHERE user_id = $2
                """,
                listing["price"],
                listing["seller_id"],
            )

            await db.execute(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                """,
                user["id"],
                listing["gift_name"],
                listing["price"],
            )

            await db.execute(
                "DELETE FROM market_listings WHERE id = $1",
                listing_id,
            )

            new_balance = buyer_balance - listing["price"]

    return json_ok(
        balance=new_balance,
        purchased=listing["gift_name"],
    )


async def api_cancel_listing(request):
    user = await get_api_user(request)

    try:
        listing_id = int(request.match_info["listing_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Неверный ID объявления")

    async with db_pool.acquire() as db:
        async with db.transaction():
            listing = await db.fetchrow(
                """
                SELECT id, gift_name, price
                FROM market_listings
                WHERE id = $1 AND seller_id = $2
                FOR UPDATE
                """,
                listing_id,
                user["id"],
            )

            if not listing:
                raise web.HTTPNotFound(text="Объявление не найдено")

            await db.execute(
                "DELETE FROM market_listings WHERE id = $1",
                listing_id,
            )

            await db.execute(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                """,
                user["id"],
                listing["gift_name"],
                listing["price"],
            )

    return json_ok(cancelled=True)

# ---------------- TELEGRAM BOT ----------------

@dp.message(CommandStart())
async def start(message: Message):
    async with db_pool.acquire() as db:
        await ensure_user(db, message.from_user.id)

    welcome_text = (
        "✦ STARS TON ✦\n"
        "🎁 GIFT MARKET\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Добро пожаловать, {message.from_user.first_name}! ✨\n\n"
        "Твой мир подарков и виртуальных звёзд уже открыт!\n\n"
        "🎁 Уникальные подарки\n"
        "💎 Редкие коллекции\n"
        "🎲 Увлекательные кейсы\n"
        "📈 Собственный рынок\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "Покупай • Открывай • Продавай\n\n"
        "⭐ Все звёзды проекта — виртуальные игровые баллы.\n"
        "Они не являются настоящей валютой Telegram.\n\n"
        "Приятной игры!"
    )

    if os.path.isfile(WELCOME_IMAGE):
        await message.answer_photo(
            photo=FSInputFile(WELCOME_IMAGE),
            caption=welcome_text,
            reply_markup=menu,
        )
    else:
        await message.answer(
            welcome_text,
            reply_markup=menu,
        )

@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "📚 STARS TON GIFT MARKET\n\n"
        "/start — главное меню\n"
        "/help — список команд\n"
        "/shop — магазин\n"
        "/inventory — инвентарь\n"
        "/balance — баланс\n"
        "/market — рынок\n"
        "/sell ID — продать подарок"
    )


@dp.message(Command("profile"))
async def profile(message: Message):
    user_id = message.from_user.id

    async with db_pool.acquire() as db:
        await ensure_user(db, user_id)

        balance = await db.fetchval(
            "SELECT balance FROM users WHERE user_id = $1",
            user_id,
        )

        gift_count = await db.fetchval(
            "SELECT COUNT(*) FROM inventory WHERE user_id = $1",
            user_id,
        )

    await message.answer(
        "👤 МОЙ ПРОФИЛЬ\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Имя: {message.from_user.full_name}\n"
        f"ID: {user_id}\n\n"
        f"💰 Баланс: {balance} Stars\n"
        f"🎁 Подарков в инвентаре: {gift_count}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⭐ STARS TON GIFT MARKET"
    )


@dp.message(Command("balance"))
@dp.message(F.text == "💰 Баланс")
async def balance(message: Message):
    async with db_pool.acquire() as db:
        await ensure_user(db, message.from_user.id)

        amount = await db.fetchval(
            "SELECT balance FROM users WHERE user_id = $1",
            message.from_user.id,
        )

    await message.answer(f"💰 Твой баланс: {amount} Stars")


@dp.message(Command("shop"))
@dp.message(F.text == "🎁 Магазин")
async def shop(message: Message):
    text = "🎁 МАГАЗИН ПОДАРКОВ\n\n"

    for number, (name, price) in gifts.items():
        text += f"{number}. {name} — {price} Stars\n"

    text += "\nЧтобы купить подарок, отправь его номер."
    await message.answer(text)


@dp.message(Command("inventory", "inventary"))
@dp.message(F.text == "📦 Мой инвентарь")
async def inventory(message: Message):
    async with db_pool.acquire() as db:
        items = await db.fetch(
            """
            SELECT id, gift_name, buy_price
            FROM inventory
            WHERE user_id = $1
            ORDER BY id
            """,
            message.from_user.id,
        )

    if not items:
        await message.answer("📦 Твой инвентарь пока пуст.")
        return

    text = "📦 ТВОЙ ИНВЕНТАРЬ\n\n"

    for item in items:
        text += (
            f"ID {item['id']}: {item['gift_name']} "
            f"— куплен за {item['buy_price']} Stars\n"
        )

    text += "\nЧтобы продать подарок, напиши: продать ID"
    await message.answer(text)


@dp.message(Command("sell"))
@dp.message(F.text == "💸 Продать подарок")
async def sell_info(message: Message):
    await message.answer(
        "💸 Чтобы продать подарок:\n"
        "1. Открой инвентарь.\n"
        "2. Посмотри ID подарка.\n"
        "3. Напиши: продать 1 (вместо 1 укажи ID)."
    )


@dp.message(Command("market"))
@dp.message(F.text == "📈 Рынок")
async def market(message: Message):
    await message.answer(
        "📈 Виртуальный рынок StarsTon\n\n"
        "Общий рынок сайта и бота подключается через сайт."
    )


@dp.message(F.text.in_(list(gifts.keys())))
async def buy(message: Message):
    user_id = message.from_user.id
    gift_name, price = gifts[message.text]

    async with db_pool.acquire() as db:
        async with db.transaction():
            await ensure_user(db, user_id)

            balance = await db.fetchval(
                """
                SELECT balance FROM users
                WHERE user_id = $1 FOR UPDATE
                """,
                user_id,
            )

            if balance < price:
                await message.answer(
                    "❌ Недостаточно Stars для покупки!"
                )
                return

            await db.execute(
                """
                UPDATE users
                SET balance = balance - $1
                WHERE user_id = $2
                """,
                price,
                user_id,
            )

            await db.execute(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                """,
                user_id,
                gift_name,
                price,
            )

    await message.answer(
        f"✅ Ты купил {gift_name} за {price} Stars!\n"
        "Подарок добавлен в инвентарь."
    )


@dp.message(F.text.startswith("продать "))
async def sell(message: Message):
    user_id = message.from_user.id

    try:
        item_id = int(message.text.split()[1])
    except (ValueError, IndexError):
        await message.answer("Напиши, например: продать 1")
        return

    async with db_pool.acquire() as db:
        async with db.transaction():
            item = await db.fetchrow(
                """
                SELECT id, gift_name, buy_price
                FROM inventory
                WHERE id = $1 AND user_id = $2
                FOR UPDATE
                """,
                item_id,
                user_id,
            )

            if not item:
                await message.answer(
                    "❌ Такой подарок не найден в твоём инвентаре."
                )
                return

            sell_price = max(1, int(item["buy_price"] * 0.8))

            await db.execute(
                "DELETE FROM inventory WHERE id = $1",
                item_id,
            )

            await db.execute(
                """
                UPDATE users
                SET balance = balance + $1
                WHERE user_id = $2
                """,
                sell_price,
                user_id,
            )

    await message.answer(
        f"✅ Ты продал {item['gift_name']} за {sell_price} Stars!"
    )


# ---------------- STARTUP / ROUTES ----------------

async def on_startup(bot: Bot):
    await init_db()
    await bot.set_webhook(WEBHOOK_URL)
    print("StarsTon Gift Market запущен!")


async def on_shutdown(bot: Bot):
    await bot.delete_webhook()

    if db_pool:
        await db_pool.close()

    await bot.session.close()


def create_app():
    app = web.Application(middlewares=[cors_middleware])

    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
    ).register(app, path=WEBHOOK_PATH)

    app.router.add_get("/api/health", api_health)
    app.router.add_get("/api/profile", api_profile)
    app.router.add_get("/api/inventory", api_inventory)

    app.router.add_get("/api/cases", api_cases)
    app.router.add_post("/api/cases/open", api_open_case)

    app.router.add_post("/api/daily/claim", api_daily_claim)

    app.router.add_post(
        "/api/inventory/{item_id}/sell",
        api_sell_item,
    )

    app.router.add_get("/api/market", api_market)
    app.router.add_post("/api/market/listings", api_create_listing)

    app.router.add_post(
        "/api/market/listings/{listing_id}/buy",
        api_buy_listing,
    )

    app.router.add_delete(
        "/api/market/listings/{listing_id}",
        api_cancel_listing,
    )

    setup_application(app, dp, bot=bot)
    return app


async def main():
    app = create_app()
    port = int(os.getenv("PORT", "10000"))

    await web._run_app(
        app,
        host="0.0.0.0",
        port=port,
    )


if __name__ == "__main__":
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    asyncio.run(main())
