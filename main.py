import asyncio
import os
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import asyncpg
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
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

# Убираем параметр channel_binding для совместимости с asyncpg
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

gifts = {
    "1": ("🌹 Роза", 50),
    "2": ("🎁 Подарок", 100),
    "3": ("💎 Алмаз", 200),
    "4": ("🚀 Ракета", 400),
    "5": ("🏆 Кубок", 500),
}

menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🎁 Магазин"),
         KeyboardButton(text="📦 Мой инвентарь")],
        [KeyboardButton(text="💰 Баланс"),
         KeyboardButton(text="💸 Продать подарок")],
        [KeyboardButton(text="📈 Рынок")]
    ],
    resize_keyboard=True
)


async def init_db():
    global db_pool

    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=5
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


async def on_startup(bot: Bot):
    await init_db()
    await bot.set_webhook(WEBHOOK_URL)
    print("StarsTon Gift Market запущен!")


async def on_shutdown(bot: Bot):
    await bot.delete_webhook()

    if db_pool:
        await db_pool.close()

    await bot.session.close()


@dp.message(CommandStart())
async def start(message: Message):
    async with db_pool.acquire() as db:
        await db.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING",
            message.from_user.id
        )

    await message.answer(
        "🎁 Добро пожаловать в StarsTon Gift Market!\n\n"
        "Твой виртуальный рынок подарков открыт!",
        reply_markup=menu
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
        await db.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING",
            user_id
        )

        balance = await db.fetchval(
            "SELECT balance FROM users WHERE user_id = $1",
            user_id
        )

        gift_count = await db.fetchval(
            "SELECT COUNT(*) FROM inventory WHERE user_id = $1",
            user_id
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
        await db.execute(
            "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING",
            message.from_user.id
        )

        amount = await db.fetchval(
            "SELECT balance FROM users WHERE user_id = $1",
            message.from_user.id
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
            message.from_user.id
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
        "Цены магазина пока фиксированные. "
        "Динамические цены добавим следующим этапом!"
    )


@dp.message(F.text.in_(list(gifts.keys())))
async def buy(message: Message):
    user_id = message.from_user.id
    gift_name, price = gifts[message.text]

    async with db_pool.acquire() as db:
        async with db.transaction():
            await db.execute(
                "INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING",
                user_id
            )

            balance = await db.fetchval(
                "SELECT balance FROM users WHERE user_id = $1 FOR UPDATE",
                user_id
            )

            if balance < price:
                await message.answer("❌ Недостаточно Stars для покупки!")
                return

            await db.execute(
                "UPDATE users SET balance = balance - $1 WHERE user_id = $2",
                price, user_id
            )

            await db.execute(
                """
                INSERT INTO inventory (user_id, gift_name, buy_price)
                VALUES ($1, $2, $3)
                """,
                user_id, gift_name, price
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
                SELECT gift_name, buy_price
                FROM inventory
                WHERE id = $1 AND user_id = $2
                FOR UPDATE
                """,
                item_id, user_id
            )

            if not item:
                await message.answer(
                    "❌ Такой подарок не найден в твоём инвентаре."
                )
                return

            sell_price = int(item["buy_price"] * 0.8)

            await db.execute(
                "DELETE FROM inventory WHERE id = $1 AND user_id = $2",
                item_id, user_id
            )

            await db.execute(
                "UPDATE users SET balance = balance + $1 WHERE user_id = $2",
                sell_price, user_id
            )

    await message.answer(
        f"✅ Ты продал {item['gift_name']} за {sell_price} Stars!"
    )


async def main():
    app = web.Application()

    SimpleRequestHandler(
        dispatcher=dp,
        bot=bot
    ).register(app, path=WEBHOOK_PATH)

    setup_application(app, dp, bot=bot)

    port = int(os.getenv("PORT", "10000"))

    await web._run_app(
        app,
        host="0.0.0.0",
        port=port
    )


if __name__ == "__main__":
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    asyncio.run(main())