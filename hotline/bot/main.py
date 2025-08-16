
import os, asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from db import wait_db, init_schema, insert_complaint, list_complaints

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")
ADMIN_IDS = set(int(x) for x in os.getenv("ADMIN_IDS","").replace(" ","").split(",") if x)

bot = Bot(BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher()

WELCOME = {
    "ru": "👋 Добро пожаловать! Выберите действие на клавиатуре ниже.",
    "uz": "👋 Xush kelibsiz! Quyidagi tugmalardan foydalaning."
}
ABOUT = {
    "ru": "ℹ️ Сервис приёма жалоб и предложений.",
    "uz": "ℹ️ Shikoyat va takliflar xizmati."
}
T = {
    "ru": {"complaint_name":"жалоба","suggestion_name":"предложение","select_category":"Выберите тип обращения:","saved":"✅ Обращение сохранено. Номер: <b>{ticket}</b>\nСпасибо!","my_empty":"У вас пока нет обращений.","my_list":"📜 Ваши обращения:","menu":"Главное меню."},
    "uz": {"complaint_name":"shikoyat","suggestion_name":"taklif","select_category":"Murojaat turini tanlang:","saved":"✅ Murojaat saqlandi. Raqam: <b>{ticket}</b>\nRahmat!","my_empty":"Hozircha murojaatlaringiz yo'q.","my_list":"📜 Sizning murojaatlaringiz:","menu":"Asosiy menyu."},
}
user_category = {}

def is_admin(msg) -> bool:
    return msg.from_user.id in ADMIN_IDS

def lang_of(msg) -> str:
    lc = (msg.from_user.language_code or "ru").lower()
    return "uz" if lc.startswith("uz") else "ru"

def kb_pinned(lang="ru"):
    labels = {"ru": ["🟥 Жалоба","🟩 Предложение","📜 Статус заявки","ℹ️ О сервисе","🌐 Язык"],
              "uz": ["🟥 Shikoyat","🟩 Taklif","📜 Mening arizalar","ℹ️ Xizmat haqida","🌐 Til"]}[lang]
    rows = [[KeyboardButton(text=labels[0]), KeyboardButton(text=labels[1])],
            [KeyboardButton(text=labels[2]), KeyboardButton(text=labels[3])],
            [KeyboardButton(text=labels[4])]]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True, input_field_placeholder="Напишите текст…")

def kb_admin_pinned(lang="ru"):
    labels = {"ru": ["📥 Жалобы","💡 Предложения","👥 Пользователи","📊 Статистика","🌐 Язык"],
              "uz": ["📥 Shikoyatlar","💡 Takliflar","👥 Foydalanuvchilar","📊 Statistika","🌐 Til"]}.get(lang, ["📥 Жалобы","💡 Предложения","👥 Пользователи","📊 Статистика","🌐 Язык"])
    rows = [[KeyboardButton(text=labels[0]), KeyboardButton(text=labels[1])],
            [KeyboardButton(text=labels[2]), KeyboardButton(text=labels[3])],
            [KeyboardButton(text=labels[4])]]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True, input_field_placeholder="Напишите текст…")

def default_kb_for(message):
    l = lang_of(message)
    return kb_admin_pinned(l) if is_admin(message) else kb_pinned(l)

async def say(message: Message, text: str):
    await message.answer(text, reply_markup=default_kb_for(message))

@dp.message(CommandStart())
async def cmd_start(message: Message):
    l = lang_of(message)
    await message.answer(WELCOME[l], reply_markup=default_kb_for(message))
    await say(message, T[l]["menu"])

@dp.message(F.text.in_({"📥 Жалобы","📥 Shikoyatlar"}))
async def admin_complaints(message: Message):
    if not is_admin(message): return
    rows = list_complaints("complaint", limit=50, offset=0)
    if not rows: return await say(message, "Жалоб нет.")
    lines = ["📥 Жалобы:", "— — —"]
    for r in rows[:20]:
        prev = (r["message_text"] or "").replace("\n"," ")
        if len(prev) > 80: prev = prev[:77] + "…"
        lines.append(f"• <b>{r['ticket_no']}</b> — <i>{r['status']}</i> — {prev}")
    await say(message, "\n".join(lines))

@dp.message(F.text.in_({"💡 Предложения","💡 Takliflar"}))
async def admin_suggestions(message: Message):
    if not is_admin(message): return
    rows = list_complaints("suggestion", limit=50, offset=0)
    if not rows: return await say(message, "Предложений нет.")
    lines = ["💡 Предложения:", "— — —"]
    for r in rows[:20]:
        prev = (r["message_text"] or "").replace("\n"," ")
        if len(prev) > 80: prev = prev[:77] + "…"
        lines.append(f"• <b>{r['ticket_no']}</b> — <i>{r['status']}</i> — {prev}")
    await say(message, "\n".join(lines))

@dp.message(F.text.regexp("(?i)(статус\s+заявки|статус|мои\s+заяв|status|my\s+tickets)"))
async def my_status(message: Message):
    rows = list_complaints(None, limit=10, offset=0, by_user=message.from_user.id)
    l = lang_of(message)
    if not rows: return await say(message, T[l]["my_empty"])
    lines = [T[l]["my_list"], "— — —"]
    for r in rows:
        cat_name = T[l]["complaint_name"] if r["category"]=="complaint" else T[l]["suggestion_name"]
        prev = (r["message_text"] or "").replace("\n"," ")
        if len(prev) > 100: prev = prev[:97] + "…"
        lines.append(f"• <b>{r['ticket_no']}</b> — {cat_name} — <i>{r['status']}</i>\n{prev}")
    await say(message, "\n\n".join(lines))

@dp.message(F.text.in_({"ℹ️ О сервисе","ℹ️ Xizmat haqida"}))
async def about(message: Message):
    l = lang_of(message)
    await say(message, ABOUT[l])

@dp.message(F.text.in_({"🌐 Язык","🌐 Til"}))
async def language_placeholder(message: Message):
    await say(message, "Скоро: выбор языка.")

BUTTON_LABELS = {
  "🟥 Жалоба","🟩 Предложение","📜 Статус заявки","ℹ️ О сервисе","🌐 Язык",
  "🟥 Shikoyat","🟩 Taklif","📜 Mening arizalar","ℹ️ Xizmat haqida","🌐 Til",
  "📥 Жалобы","💡 Предложения","👥 Пользователи","📊 Статистика",
  "📥 Shikoyatlar","💡 Takliflar","👥 Foydalanuvchilar","📊 Statistika"
}

@dp.message(F.text.in_({"🟥 Жалоба","🟩 Предложение","🟥 Shikoyat","🟩 Taklif"}))
async def pick_category(message: Message):
    l = lang_of(message)
    user_category[message.from_user.id] = "complaint" if ("🟥" in message.text or "Shikoyat" in message.text) else "suggestion"
    await say(message, T[l]["select_category"] + " ✅")

@dp.message(F.text & ~F.text.in_(BUTTON_LABELS))
async def any_text(message: Message):
    l = lang_of(message)
    cat = user_category.get(message.from_user.id)
    if not cat:
        return await say(message, T[l]["select_category"])
    ticket = insert_complaint(
        user_id=message.from_user.id,
        username=message.from_user.username,
        full_name=(message.from_user.full_name or ""),
        category=cat,
        message_text=message.text
    )
    user_category.pop(message.from_user.id, None)
    await say(message, T[l]["saved"].format(ticket=ticket))

async def main():
    wait_db()
    init_schema()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
