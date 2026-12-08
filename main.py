

import asyncio
import os

import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.client.session.aiohttp import AiohttpSession
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN в .env")

DB = "market.db"

session = AiohttpSession(proxy="http://127.0.0.1:10808")
bot = Bot(token=TOKEN, session=session)
dp = Dispatcher()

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
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 1000
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                gift_name TEXT NOT NULL,
                buy_price INTEGER NOT NULL
            )
        """)
        await db.commit()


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
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user_id,)
        )

        cursor = await db.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        cursor = await db.execute(
            "SELECT COUNT(*) FROM inventory WHERE user_id = ?",
            (user_id,)
        )
        gift_count = (await cursor.fetchone())[0]

        await db.commit()

    name = message.from_user.full_name

    await message.answer(
        "👤 МОЙ ПРОФИЛЬ\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"Имя: {name}\n"
        f"ID: {user_id}\n\n"
        f"💰 Баланс: {row[0]} Stars\n"
        f"🎁 Подарков в инвентаре: {gift_count}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⭐ STARS TON GIFT MARKET"
    )

    

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🎁 Добро пожаловать в StarsTon Gift Market!\n\n"
        "Твой виртуальный рынок подарков открыт!",
        reply_markup=menu
    )

    

@dp.message(Command("balance"))
@dp.message(F.text == "💰 Баланс")
async def balance(message: Message):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (message.from_user.id,)
        )
        cursor = await db.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (message.from_user.id,)
        )
        row = await cursor.fetchone()

    await message.answer(f"💰 Твой баланс: {row[0]} Stars")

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
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "SELECT id, gift_name, buy_price FROM inventory WHERE user_id = ?",
            (message.from_user.id,)
        )
        items = await cursor.fetchall()

    if not items:
        await message.answer("📦 Твой инвентарь пока пуст.")
        return

    text = "📦 ТВОЙ ИНВЕНТАРЬ\n\n"
    for item_id, name, price in items:
        text += f"ID {item_id}: {name} — куплен за {price} Stars\n"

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

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user_id,)
        )

        cursor = await db.execute(
            "SELECT balance FROM users WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        if row[0] < price:
            await message.answer("❌ Недостаточно Stars для покупки!")
            return

        await db.execute(
            "UPDATE users SET balance = balance - ? WHERE user_id = ?",
            (price, user_id)
        )
        await db.execute(
            "INSERT INTO inventory (user_id, gift_name, buy_price) VALUES (?, ?, ?)",
            (user_id, gift_name, price)
        )
        await db.commit()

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

    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "SELECT gift_name, buy_price FROM inventory WHERE id = ? AND user_id = ?",
            (item_id, user_id)
        )
        item = await cursor.fetchone()

        if not item:
            await message.answer("❌ Такой подарок не найден в твоём инвентаре.")
            return

        name, buy_price = item
        sell_price = int(buy_price * 0.8)

        await db.execute(
            "DELETE FROM inventory WHERE id = ? AND user_id = ?",
            (item_id, user_id)
        )
        await db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (sell_price, user_id)
        )
        await db.commit()

    await message.answer(
        f"✅ Ты продал {name} за {sell_price} Stars!"
    )


async def main():
    await init_db()
    print("StarsTon Gift Market подключается...")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

