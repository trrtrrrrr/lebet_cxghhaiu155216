import asyncio
import logging
import random
import sqlite3
import uuid

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
)

# ==================== CONFIG ====================
BOT_TOKEN = "9028895296:AAHF1dLX2fhwVxVtr2Z8u2jzDPPQU4D9ZiE"   # ⚠️ ОТОЗВИ ТОКЕН!
ADMIN_ID = 6661988889
ADMIN_USERNAME = "lekspt"
PAY_PHONE = "+7 964 998 18 11"
MIN_DEPOSIT = 40
MIN_WITHDRAW = 150
MIN_BET = 10
MIN_PVP_BET = 10
DEPOSIT_FEE = 0.10
WITHDRAW_FEE = 0.10
DB_PATH = "bot.db"

ROULETTE_MULTS = {"red": 1.5, "black": 1.5, "green": 2.0}
ROULETTE_WEIGHTS = {"red": 9, "black": 9, "green": 2}
COLOR_EMOJI = {"red": "🔴", "black": "⚫", "green": "🟢"}
COLOR_NAME = {"red": "Красный", "black": "Чёрный", "green": "Зелёный"}

ROCKET_MAX = 3.0
ROCKET_STEP = 0.1
ROCKET_TICK = 0.35

UPGRADER_MAX_WIN = 600
UPGRADER_EDGE = 0.05

BUCKSHOT_WIN_TARGET = 7

RULES_TEXT = """📜 ПРАВИЛА БОТА

1. Все ставки и переводы осуществляются добровольно.
2. Пополнение — минимум 40₽ (при оплате учитывайте +10%).
3. Вывод — минимум 150₽ (с удержанием 10%).
4. Администрация не несёт ответственности за потерю средств в результате ставок.
5. Запрещено мошенничество и попытки обмана бота.
6. Любые споры решаются с админом @lekspt.

Нажимая «Я согласен с правилами», вы подтверждаете, что ознакомились с ними и согласны."""

INSTRUCTIONS = {
    "roulette": (
        "🎰 <b>РУЛЕТКА</b>\n\n"
        "Выберите цвет: 🔴 красный, ⚫ чёрный или 🟢 зелёный.\n"
        "Затем нажмите «Крутить».\n\n"
        "• 🔴 Красный: ×1.5\n"
        "• ⚫ Чёрный: ×1.5\n"
        "• 🟢 Зелёный: ×2\n\n"
        "Шансы: ⚫ 9/20, 🔴 9/20, 🟢 2/20"
    ),
    "rocket": (
        "🚀 <b>РАКЕТКА</b>\n\n"
        "Ставка списывается сразу. Ракета летит от 1.0× до 3.0×.\n"
        "Вовремя нажмите <b>СТОП</b>, чтобы забрать выигрыш (ставка × текущий коэффициент).\n"
        "Если ракета взорвётся — ставка сгорает.\n\n"
        "Чем дольше летит — тем выше риск и выигрыш."
    ),
    "upgrader": (
        "⬆️ <b>UPGRADER</b>\n\n"
        "Выберите ставку и желаемую сумму выигрыша (до 600₽).\n"
        "Шанс = (ставка / цель) × 95%.\n\n"
        "• Выиграли — получаете выбранную сумму\n"
        "• Проиграли — теряете ставку\n\n"
        "Чем выше цель — тем ниже шанс."
    ),
    "rps": (
        "✊✌️✋ <b>КАМЕНЬ • НОЖНИЦЫ • БУМАГА</b>\n\n"
        "Каждый раунд вы и противник выбираете один вариант. 5 секунд на ход.\n\n"
        "• ✊ Камень бьёт ✌️ Ножницы\n"
        "• ✌️ Ножницы бьют ✋ Бумагу\n"
        "• ✋ Бумага бьёт ✊ Камень\n\n"
        "Ничья — раунд переигрывается. До 5 побед."
    ),
    "coin": (
        "🪙 <b>ОРЁЛ И РЕШКА</b>\n\n"
        "Случайный игрок загадывает сторону монеты (🦅 орёл / 🪙 решка).\n"
        "Монета подбрасывается.\n\n"
        "• Угадал — забираешь ставку соперника\n"
        "• Не угадал — соперник забирает твою"
    ),
    "buckshot": (
        "🔫 <b>BACK SHOT ROULETTE</b>\n\n"
        "Русская рулетка на двоих. Каждый барабан — 3-5 патронов. "
        "Вы увидите количество боевых и холостых (порядок неизвестен).\n\n"
        "Стреляете по очереди. На ходу выбираете:\n"
        "• 🎯 <b>В себя + холостой</b> → ещё один ход\n"
        "• 🎯 <b>В себя + боевой</b> → раунд сопернику\n"
        "• 🎯 <b>В противника + боевой</b> → раунд вам\n"
        "• 🎯 <b>В противника + холостой</b> → ход переходит\n\n"
        "До 7 побед."
    ),
}

# ==================== DB ====================
def db_conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def db_init():
    c = db_conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY,
        username TEXT, phone TEXT, bank TEXT,
        balance REAL DEFAULT 0, registered INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE, opt1 TEXT, opt2 TEXT,
        coef1 REAL, coef2 REAL,
        status TEXT DEFAULT 'open', winner INTEGER
    );
    CREATE TABLE IF NOT EXISTS bets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, event_id INTEGER,
        option INTEGER, amount REAL,
        status TEXT DEFAULT 'pending'
    );
    CREATE TABLE IF NOT EXISTS deposits(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, amount REAL,
        status TEXT DEFAULT 'pending'
    );
    CREATE TABLE IF NOT EXISTS withdrawals(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, amount REAL,
        phone TEXT, bank TEXT,
        status TEXT DEFAULT 'pending'
    );
    CREATE TABLE IF NOT EXISTS promocodes(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        amount REAL NOT NULL,
        active INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS promo_uses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        promo_id INTEGER NOT NULL,
        UNIQUE(user_id, promo_id)
    );
    """)
    c.commit(); c.close()

def db_get_user(uid):
    c = db_conn(); r = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone(); c.close(); return r

def db_get_user_by_username(u):
    c = db_conn(); r = c.execute("SELECT * FROM users WHERE username=?", (u,)).fetchone(); c.close(); return r

def db_save_user(uid, username, phone, bank):
    c = db_conn()
    c.execute("""INSERT INTO users(user_id, username, phone, bank, balance, registered)
        VALUES(?, ?, ?, ?, 0, 1)
        ON CONFLICT(user_id) DO UPDATE SET
        username=excluded.username, phone=excluded.phone, bank=excluded.bank, registered=1""",
        (uid, username, phone, bank))
    c.commit(); c.close()

def db_change_balance(uid, delta):
    c = db_conn(); c.execute("UPDATE users SET balance=ROUND(balance+?,2) WHERE user_id=?", (delta, uid)); c.commit(); c.close()

def db_create_event(name, o1, o2, c1, c2):
    c = db_conn(); c.execute("INSERT INTO events(name,opt1,opt2,coef1,coef2) VALUES(?,?,?,?,?)", (name,o1,o2,c1,c2)); c.commit(); c.close()

def db_get_event_by_name(name):
    c = db_conn(); r = c.execute("SELECT * FROM events WHERE name=?", (name,)).fetchone(); c.close(); return r

def db_get_event(eid):
    c = db_conn(); r = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone(); c.close(); return r

def db_get_open_events():
    c = db_conn(); r = c.execute("SELECT * FROM events WHERE status='open'").fetchall(); c.close(); return r

def db_close_event(eid, w):
    c = db_conn(); c.execute("UPDATE events SET status='closed', winner=? WHERE id=?", (w, eid)); c.commit(); c.close()

def db_create_bet(uid, eid, opt, amt):
    c = db_conn(); c.execute("INSERT INTO bets(user_id,event_id,option,amount) VALUES(?,?,?,?)", (uid,eid,opt,amt)); c.commit(); c.close()

def db_get_event_bets(eid):
    c = db_conn(); r = c.execute("SELECT * FROM bets WHERE event_id=? AND status='pending'", (eid,)).fetchall(); c.close(); return r

def db_update_bet_status(bid, s):
    c = db_conn(); c.execute("UPDATE bets SET status=? WHERE id=?", (s, bid)); c.commit(); c.close()

def db_create_deposit(uid, amt):
    c = db_conn(); cur = c.execute("INSERT INTO deposits(user_id,amount) VALUES(?,?)", (uid,amt)); c.commit(); rid = cur.lastrowid; c.close(); return rid

def db_get_deposit(did):
    c = db_conn(); r = c.execute("SELECT * FROM deposits WHERE id=?", (did,)).fetchone(); c.close(); return r

def db_update_deposit_status(did, s):
    c = db_conn(); c.execute("UPDATE deposits SET status=? WHERE id=?", (s, did)); c.commit(); c.close()

def db_create_withdrawal(uid, amt, phone, bank):
    c = db_conn(); cur = c.execute("INSERT INTO withdrawals(user_id,amount,phone,bank) VALUES(?,?,?,?)", (uid,amt,phone,bank)); c.commit(); rid = cur.lastrowid; c.close(); return rid

def db_get_withdrawal(wid):
    c = db_conn(); r = c.execute("SELECT * FROM withdrawals WHERE id=?", (wid,)).fetchone(); c.close(); return r

def db_update_withdrawal_status(wid, s):
    c = db_conn(); c.execute("UPDATE withdrawals SET status=? WHERE id=?", (s, wid)); c.commit(); c.close()

def db_promo_add(code, amount):
    c = db_conn()
    try:
        c.execute("INSERT INTO promocodes(code,amount) VALUES(?,?)", (code.upper(), amount))
        c.commit(); return True
    except sqlite3.IntegrityError:
        return False
    finally:
        c.close()

def db_promo_get(code):
    c = db_conn(); r = c.execute("SELECT * FROM promocodes WHERE code=?", (code.upper(),)).fetchone(); c.close(); return r

def db_promo_set_code(pid, new_code):
    c = db_conn()
    try:
        c.execute("UPDATE promocodes SET code=? WHERE id=?", (new_code.upper(), pid))
        c.commit(); return True
    except sqlite3.IntegrityError:
        return False
    finally:
        c.close()

def db_promo_set_amount(pid, amount):
    c = db_conn(); c.execute("UPDATE promocodes SET amount=? WHERE id=?", (amount, pid)); c.commit(); c.close()

def db_promo_del(pid):
    c = db_conn(); c.execute("DELETE FROM promocodes WHERE id=?", (pid,)); c.commit(); c.close()

def db_promo_list():
    c = db_conn(); r = c.execute("SELECT * FROM promocodes ORDER BY id").fetchall(); c.close(); return r

def db_promo_used(uid, pid):
    c = db_conn(); r = c.execute("SELECT 1 FROM promo_uses WHERE user_id=? AND promo_id=?", (uid, pid)).fetchone(); c.close(); return r is not None

def db_promo_mark(uid, pid):
    c = db_conn(); c.execute("INSERT OR IGNORE INTO promo_uses(user_id, promo_id) VALUES(?,?)", (uid, pid)); c.commit(); c.close()

# ==================== KEYBOARDS ====================
def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главная", callback_data="menu_main")],
        [InlineKeyboardButton(text="⚔️ Игра 1 на 1", callback_data="menu_pvp")],
        [InlineKeyboardButton(text="🎲 Одиночные игры", callback_data="menu_single")],
        [InlineKeyboardButton(text="🎟 Промокод", callback_data="menu_promo")],
        [InlineKeyboardButton(text="💰 Пополнить", callback_data="menu_deposit")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="menu_profile")],
    ])

def single_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 Рулетка", callback_data="single_info_roulette")],
        [InlineKeyboardButton(text="🚀 Ракетка", callback_data="single_info_rocket")],
        [InlineKeyboardButton(text="⬆️ Upgrader", callback_data="single_info_upgrader")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
    ])

def pvp_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✊✌️✋ КНБ", callback_data="pvp_info_rps")],
        [InlineKeyboardButton(text="🪙 Орёл и решка", callback_data="pvp_info_coin")],
        [InlineKeyboardButton(text="🔫 Back Shot Roulette", callback_data="pvp_info_buckshot")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
    ])

def stop_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛑 СТОП", callback_data="rocket_stop")],
    ])

def rocket_end_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔁 Ещё раз", callback_data="rocket_start")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="back_menu")],
    ])

async def safe_edit(cq: CallbackQuery, text, reply_markup=None):
    try:
        await cq.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        try: await cq.message.delete()
        except Exception: pass
        await cq.bot.send_message(cq.from_user.id, text, reply_markup=reply_markup)

# ==================== FSM ====================
class Reg(StatesGroup):
    phone = State(); bank = State(); agree = State()

class BetState(StatesGroup):
    amount = State()

class DepositState(StatesGroup):
    amount = State()

class WithdrawState(StatesGroup):
    amount = State()

class PvPInvite(StatesGroup):
    opponent = State()

class PvPBet(StatesGroup):
    amount = State()

class PromoState(StatesGroup):
    code = State()

class RouletteState(StatesGroup):
    amount = State()
    color = State()

class RocketState(StatesGroup):
    amount = State()

class UpgraderState(StatesGroup):
    amount = State()
    target = State()

invites = {}
active_games = {}
rocket_games = {}
coin_games = {}
buckshot_games = {}

router = Router()

# ==================== COMMANDS ====================
@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    await state.clear()
    u = db_get_user(msg.from_user.id)
    if u and u["registered"]:
        await msg.answer(f"👋 С возвращением, @{msg.from_user.username or msg.from_user.first_name}!\n\nГлавное меню:",
                         reply_markup=main_menu_kb())
        return
    await state.set_state(Reg.phone)
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Отправить телефон", request_contact=True)]],
                             resize_keyboard=True, one_time_keyboard=True)
    await msg.answer("Добро пожаловать! Начнём регистрацию.\n\n1️⃣ Введите ваш номер телефона (или отправьте кнопкой):", reply_markup=kb)

@router.message(Command("cancel"))
async def cmd_cancel(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Отменено.", reply_markup=main_menu_kb())

@router.message(Command("create"))
async def cmd_create(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split()[1:]
    if len(parts) != 5:
        await msg.answer("Формат: /create название_события вариант1 вариант2 коэф1 коэф2"); return
    name, o1, o2, c1s, c2s = parts
    name = name.replace("_", " "); o1 = o1.replace("_", " "); o2 = o2.replace("_", " ")
    try: c1 = float(c1s.replace(",", ".")); c2 = float(c2s.replace(",", "."))
    except: await msg.answer("Коэфы должны быть числами."); return
    if db_get_event_by_name(name):
        await msg.answer("Событие с таким названием уже есть."); return
    db_create_event(name, o1, o2, c1, c2)
    await msg.answer(f"✅ Событие «{name}» создано:\n1) {o1} — x{c1}\n2) {o2} — x{c2}")

@router.message(Command("win"))
async def cmd_win(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split(maxsplit=2)
    if len(parts) < 3:
        await msg.answer("Формат: /win название_события название_выигравшего"); return
    name = parts[1].replace("_", " "); winner_name = parts[2].replace("_", " ")
    ev = db_get_event_by_name(name)
    if not ev: await msg.answer("Событие не найдено."); return
    if ev["status"] != "open": await msg.answer("Уже закрыто."); return
    if winner_name == ev["opt1"]: w, coef = 1, ev["coef1"]
    elif winner_name == ev["opt2"]: w, coef = 2, ev["coef2"]
    else: await msg.answer("Вариант не найден."); return
    bets = db_get_event_bets(ev["id"]); win_count = 0
    for b in bets:
        if b["option"] == w:
            payout = round(b["amount"] * coef, 2)
            db_change_balance(b["user_id"], payout)
            db_update_bet_status(b["id"], "win")
            try: await msg.bot.send_message(b["user_id"], f"🎉 Ставка на «{name}» выиграла! +{payout:.2f}₽")
            except: pass
            win_count += 1
        else:
            db_update_bet_status(b["id"], "lose")
            try: await msg.bot.send_message(b["user_id"], f"😢 Ставка на «{name}» проиграла.")
            except: pass
    db_close_event(ev["id"], w)
    await msg.answer(f"✅ «{name}» закрыто. Победителей: {win_count}")

@router.message(Command("promo_add"))
async def cmd_promo_add(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split()
    if len(parts) != 3:
        await msg.answer("Формат: /promo_add КОД СУММА"); return
    code = parts[1].upper()
    try: amount = float(parts[2].replace(",", "."))
    except: await msg.answer("Сумма должна быть числом."); return
    if amount <= 0:
        await msg.answer("Сумма должна быть > 0."); return
    if db_promo_add(code, amount):
        await msg.answer(f"✅ Промокод <code>{code}</code> на {amount:.2f}₽ создан.")
    else:
        await msg.answer("Такой промокод уже существует.")

@router.message(Command("promo_setcode"))
async def cmd_promo_setcode(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split()
    if len(parts) != 3:
        await msg.answer("Формат: /promo_setcode СТАРЫЙ НОВЫЙ"); return
    old, new = parts[1].upper(), parts[2].upper()
    p = db_promo_get(old)
    if not p: await msg.answer("Промокод не найден."); return
    if db_promo_set_code(p["id"], new):
        await msg.answer(f"✅ <code>{old}</code> → <code>{new}</code>")
    else: await msg.answer("Новый код уже существует.")

@router.message(Command("promo_setamount"))
async def cmd_promo_setamount(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split()
    if len(parts) != 3:
        await msg.answer("Формат: /promo_setamount КОД СУММА"); return
    code = parts[1].upper()
    try: amount = float(parts[2].replace(",", "."))
    except: await msg.answer("Сумма должна быть числом."); return
    p = db_promo_get(code)
    if not p: await msg.answer("Промокод не найден."); return
    db_promo_set_amount(p["id"], amount)
    await msg.answer(f"✅ <code>{code}</code> → {amount:.2f}₽")

@router.message(Command("promo_del"))
async def cmd_promo_del(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    parts = msg.text.split()
    if len(parts) != 2:
        await msg.answer("Формат: /promo_del КОД"); return
    code = parts[1].upper()
    p = db_promo_get(code)
    if not p: await msg.answer("Промокод не найден."); return
    db_promo_del(p["id"])
    await msg.answer(f"✅ Промокод <code>{code}</code> удалён.")

@router.message(Command("promo_list"))
async def cmd_promo_list(msg: Message):
    if msg.from_user.id != ADMIN_ID:
        await msg.answer("⛔ Нет прав."); return
    promos = db_promo_list()
    if not promos:
        await msg.answer("Нет промокодов."); return
    text = "🎟 <b>Промокоды:</b>\n\n"
    for p in promos:
        text += f"<code>{p['code']}</code> → {p['amount']:.2f}₽\n"
    await msg.answer(text)

# ==================== REGISTRATION ====================
@router.message(Reg.phone)
async def reg_phone(msg: Message, state: FSMContext):
    if msg.contact:
        phone = msg.contact.phone_number
        if not phone.startswith("+"): phone = "+" + phone
    elif msg.text and msg.text.startswith("+"):
        phone = msg.text.strip()
    else:
        await msg.answer("Введите номер в формате +7XXXXXXXXXX или отправьте контакт кнопкой."); return
    await state.update_data(phone=phone)
    await state.set_state(Reg.bank)
    banks = ["Сбер", "Т-Банк", "Озон", "ВТБ", "Альфа"]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=b, callback_data=f"bank_{b}")] for b in banks])
    await msg.answer("2️⃣ Выберите ваш банк:", reply_markup=ReplyKeyboardRemove())
    await msg.answer("Банк:", reply_markup=kb)

@router.callback_query(Reg.bank, F.data.startswith("bank_"))
async def reg_bank(cq: CallbackQuery, state: FSMContext):
    bank = cq.data[len("bank_"):]
    await state.update_data(bank=bank, agreed=False)
    await state.set_state(Reg.agree)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Я согласен с правилами", callback_data="rules_show")],
        [InlineKeyboardButton(text="⬜ Поставить галочку", callback_data="rules_check")],
        [InlineKeyboardButton(text="➡️ Далее", callback_data="rules_next")],
    ])
    await cq.message.edit_text("3️⃣ Нажмите на текст «Я согласен с правилами», затем поставьте галочку и «Далее».", reply_markup=kb)
    await cq.answer()

@router.callback_query(F.data == "rules_show")
async def rules_show(cq: CallbackQuery):
    await cq.message.answer(RULES_TEXT); await cq.answer()

@router.callback_query(F.data == "rules_check")
async def rules_check(cq: CallbackQuery, state: FSMContext):
    if (await state.get_state()) != Reg.agree.state:
        await cq.answer("Неактуально", show_alert=True); return
    await state.update_data(agreed=True)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Я согласен с правилами", callback_data="rules_show")],
        [InlineKeyboardButton(text="✅ Галочка поставлена", callback_data="rules_check")],
        [InlineKeyboardButton(text="➡️ Далее", callback_data="rules_next")],
    ])
    try: await cq.message.edit_reply_markup(reply_markup=kb)
    except: pass
    await cq.answer("Галочка поставлена ✅")

@router.callback_query(F.data == "rules_next")
async def rules_next(cq: CallbackQuery, state: FSMContext):
    if (await state.get_state()) != Reg.agree.state:
        await cq.answer("Неактуально", show_alert=True); return
    data = await state.get_data()
    if not data.get("agreed"):
        await cq.answer("Сначала поставьте галочку!", show_alert=True); return
    db_save_user(cq.from_user.id, cq.from_user.username, data["phone"], data["bank"])
    await state.clear()
    await cq.message.edit_text("✅ Регистрация завершена!")
    await cq.message.answer("Главное меню:", reply_markup=main_menu_kb())
    await cq.answer()

# ==================== MAIN MENU ====================
@router.callback_query(F.data == "back_menu")
async def back_menu(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(cq, "Главное меню:", reply_markup=main_menu_kb())
    await cq.answer()

@router.callback_query(F.data == "menu_main")
async def menu_main(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    events = db_get_open_events()
    if not events:
        await safe_edit(cq, "📊 Активных событий пока нет.", reply_markup=main_menu_kb()); await cq.answer(); return
    rows = [[InlineKeyboardButton(text=f"🎯 {e['name']}", callback_data=f"ev_{e['id']}")] for e in events]
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")])
    await safe_edit(cq, "📊 Выберите событие:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cq.answer()

@router.callback_query(F.data.startswith("ev_"))
async def event_view(cq: CallbackQuery):
    eid = int(cq.data.split("_")[1])
    ev = db_get_event(eid)
    if not ev or ev["status"] != "open":
        await cq.answer("Событие недоступно", show_alert=True); return
    text = f"🎯 <b>{ev['name']}</b>\n\n1️⃣ {ev['opt1']} — <b>x{ev['coef1']}</b>\n2️⃣ {ev['opt2']} — <b>x{ev['coef2']}</b>\n\nВыберите вариант:"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"1️⃣ {ev['opt1']} x{ev['coef1']}", callback_data=f"bet_{eid}_1")],
        [InlineKeyboardButton(text=f"2️⃣ {ev['opt2']} x{ev['coef2']}", callback_data=f"bet_{eid}_2")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_main")],
    ])
    await safe_edit(cq, text, reply_markup=kb); await cq.answer()

@router.callback_query(F.data.startswith("bet_"))
async def bet_choose(cq: CallbackQuery, state: FSMContext):
    _, eid_s, opt_s = cq.data.split("_"); eid = int(eid_s); opt = int(opt_s)
    ev = db_get_event(eid)
    if not ev or ev["status"] != "open":
        await cq.answer("Событие недоступно", show_alert=True); return
    coef = ev["coef1"] if opt == 1 else ev["coef2"]
    optname = ev["opt1"] if opt == 1 else ev["opt2"]
    await state.update_data(bet_eid=eid, bet_opt=opt, bet_coef=coef, bet_optname=optname)
    await state.set_state(BetState.amount)
    await cq.message.answer(f"Вы выбрали: «{optname}» (x{coef}).\n\n💰 Введите сумму ставки (мин. {MIN_BET}₽):")
    await cq.answer()

@router.message(BetState.amount)
async def bet_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_BET:
        await msg.answer(f"Минимальная ставка {MIN_BET}₽."); return
    data = await state.get_data()
    u = db_get_user(msg.from_user.id)
    if u["balance"] < amount:
        await msg.answer(f"❌ Недостаточно средств. Баланс: {u['balance']:.2f}₽"); return
    db_change_balance(msg.from_user.id, -amount)
    db_create_bet(msg.from_user.id, data["bet_eid"], data["bet_opt"], amount)
    await state.clear()
    await msg.answer(f"✅ Ставка {amount:.2f}₽ на «{data['bet_optname']}» принята!", reply_markup=main_menu_kb())

# ==================== DEPOSIT ====================
@router.callback_query(F.data == "menu_deposit")
async def menu_deposit(cq: CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(DepositState.amount)
    await safe_edit(cq,
        f"💰 Выберите сумму пополнения (мин. {MIN_DEPOSIT}₽).\n\n⚠️ При пополнении оплатите сверху 10%.\n\nВведите сумму:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")]]))
    await cq.answer()

@router.message(DepositState.amount)
async def deposit_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_DEPOSIT:
        await msg.answer(f"Минимум {MIN_DEPOSIT}₽."); return
    total = round(amount * (1 + DEPOSIT_FEE), 2)
    await state.update_data(dep_amount=amount, dep_total=total)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Я перевел", callback_data="deposit_paid")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
    ])
    await msg.answer(
        f"💳 Переведите по номеру:\n<code>{PAY_PHONE}</code>\n\n"
        f"Сумма к переводу: <b>{total:.2f}₽</b> (в т.ч. +10%)\n"
        f"К зачислению: <b>{amount:.2f}₽</b>\n\nПосле перевода нажмите «Я перевел».",
        reply_markup=kb)

@router.callback_query(F.data == "deposit_paid")
async def deposit_paid(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if "dep_amount" not in data:
        await cq.answer("Сессия истекла, начните заново", show_alert=True); return
    amount = data["dep_amount"]
    dep_id = db_create_deposit(cq.from_user.id, amount)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"dep_ok_{dep_id}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"dep_no_{dep_id}")],
    ])
    uname = cq.from_user.username or f"id{cq.from_user.id}"
    await cq.bot.send_message(ADMIN_ID, f"💸 Заявка на пополнение\nПользователь: @{uname}\nСумма: {amount:.2f}₽", reply_markup=kb)
    await safe_edit(cq, "⏳ Пополнение на проверке, ожидайте. Проверка до 30 минут.", reply_markup=None)
    await state.clear(); await cq.answer()

@router.callback_query(F.data.startswith("dep_ok_"))
async def dep_ok(cq: CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("⛔", show_alert=True); return
    dep_id = int(cq.data.split("_")[2]); d = db_get_deposit(dep_id)
    if not d or d["status"] != "pending":
        await cq.answer("Уже обработано", show_alert=True); return
    db_update_deposit_status(dep_id, "approved")
    db_change_balance(d["user_id"], d["amount"])
    try: await cq.bot.send_message(d["user_id"], f"✅ Пополнение на {d['amount']:.2f}₽ подтверждено!")
    except: pass
    await cq.message.edit_text((cq.message.text or "") + "\n\n✅ Подтверждено"); await cq.answer()

@router.callback_query(F.data.startswith("dep_no_"))
async def dep_no(cq: CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("⛔", show_alert=True); return
    dep_id = int(cq.data.split("_")[2]); d = db_get_deposit(dep_id)
    if not d or d["status"] != "pending":
        await cq.answer("Уже обработано", show_alert=True); return
    db_update_deposit_status(dep_id, "declined")
    try: await cq.bot.send_message(d["user_id"], f"❌ Оплата не пришла. Если это ошибка — напишите админу @{ADMIN_USERNAME}")
    except: pass
    await cq.message.edit_text((cq.message.text or "") + "\n\n❌ Отклонено"); await cq.answer()

# ==================== PROFILE ====================
@router.callback_query(F.data == "menu_profile")
async def menu_profile(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    u = db_get_user(cq.from_user.id)
    uname = cq.from_user.username or cq.from_user.first_name
    text = (f"👤 Профиль\n\nНик: @{uname}\nТелефон: {u['phone']}\nБанк: {u['bank']}\n"
            f"💵 Баланс: <b>{u['balance']:.2f}₽</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Вывести средства", callback_data="withdraw_start")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
    ])
    sent_photo = False
    try:
        photos = await cq.bot.get_user_profile_photos(cq.from_user.id, limit=1)
        if photos.total_count > 0:
            file_id = photos.photos[0][-1].file_id
            await cq.message.answer_photo(file_id, caption=text, reply_markup=kb)
            try: await cq.message.delete()
            except: pass
            sent_photo = True
    except Exception as e:
        logging.warning(f"avatar error: {e}")
    if not sent_photo:
        await safe_edit(cq, text, reply_markup=kb)
    await cq.answer()

@router.callback_query(F.data == "withdraw_start")
async def withdraw_start(cq: CallbackQuery, state: FSMContext):
    await state.set_state(WithdrawState.amount)
    await cq.message.answer(f"💸 Введите сумму для вывода (мин. {MIN_WITHDRAW}₽).\nКомиссия 10%.\n\nВведите сумму или /cancel.")
    await cq.answer()

@router.message(WithdrawState.amount)
async def withdraw_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_WITHDRAW:
        await msg.answer(f"Минимум {MIN_WITHDRAW}₽."); return
    u = db_get_user(msg.from_user.id)
    if u["balance"] < amount:
        await msg.answer(f"❌ Недостаточно средств. Баланс: {u['balance']:.2f}₽"); return
    to_send = round(amount * (1 - WITHDRAW_FEE), 2)
    db_change_balance(msg.from_user.id, -amount)
    wid = db_create_withdrawal(msg.from_user.id, to_send, u["phone"], u["bank"])
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Сумма отправлена", callback_data=f"wd_paid_{wid}")]])
    uname = msg.from_user.username or f"id{msg.from_user.id}"
    await msg.bot.send_message(ADMIN_ID,
        f"💸 Заявка на вывод\nПользователь: @{uname}\nСумма к отправке: {to_send:.2f}₽ (запрошено {amount:.2f}₽, комиссия 10%)\nНомер: {u['phone']}\nБанк: {u['bank']}",
        reply_markup=kb)
    await state.clear()
    await msg.answer(f"✅ Заявка на вывод {amount:.2f}₽ отправлена.\nК получению: {to_send:.2f}₽ (комиссия 10%)", reply_markup=main_menu_kb())

@router.callback_query(F.data.startswith("wd_paid_"))
async def wd_paid(cq: CallbackQuery):
    if cq.from_user.id != ADMIN_ID:
        await cq.answer("⛔", show_alert=True); return
    wid = int(cq.data.split("_")[2]); w = db_get_withdrawal(wid)
    if not w or w["status"] != "pending":
        await cq.answer("Уже обработано", show_alert=True); return
    db_update_withdrawal_status(wid, "paid")
    try: await cq.bot.send_message(w["user_id"], f"✅ Вывод {w['amount']:.2f}₽ отправлен.")
    except: pass
    await cq.message.edit_text((cq.message.text or "") + "\n\n✅ Сумма отправлена"); await cq.answer()

# ==================== PROMO (user) ====================
@router.callback_query(F.data == "menu_promo")
async def menu_promo(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(PromoState.code)
    await safe_edit(cq,
        "🎟 <b>Активация промокода</b>\n\nОтправьте промокод сообщением:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")]]))
    await cq.answer()

@router.message(PromoState.code)
async def promo_enter(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите промокод текстом или /cancel."); return
    code = msg.text.strip().upper()
    p = db_promo_get(code)
    if not p or not p["active"]:
        await msg.answer("❌ Промокод не найден."); return
    if db_promo_used(msg.from_user.id, p["id"]):
        await msg.answer("❌ Вы уже использовали этот промокод."); return
    db_promo_mark(msg.from_user.id, p["id"])
    db_change_balance(msg.from_user.id, p["amount"])
    await state.clear()
    u = db_get_user(msg.from_user.id)
    await msg.answer(
        f"✅ Промокод активирован!\n+{p['amount']:.2f}₽\nБаланс: {u['balance']:.2f}₽",
        reply_markup=main_menu_kb())

# ==================== SINGLE GAMES MENU ====================
@router.callback_query(F.data == "menu_single")
async def menu_single(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(cq, "🎲 <b>Одиночные игры</b>\n\nВыберите игру:", reply_markup=single_menu_kb())
    await cq.answer()

@router.callback_query(F.data.startswith("single_info_"))
async def single_info(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    game_type = cq.data[len("single_info_"):]
    play_cb = {"roulette": "roulette_start", "rocket": "rocket_start", "upgrader": "upgrader_start"}[game_type]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Играть", callback_data=play_cb)],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")],
    ])
    await safe_edit(cq, INSTRUCTIONS[game_type], reply_markup=kb)
    await cq.answer()

# ---------- Roulette ----------
@router.callback_query(F.data == "roulette_start")
async def roulette_start(cq: CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(RouletteState.amount)
    await safe_edit(cq,
        f"🎰 <b>Рулетка</b>\n\nВведите сумму ставки (мин. {MIN_BET}₽):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")]]))
    await cq.answer()

@router.message(RouletteState.amount)
async def roulette_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_BET:
        await msg.answer(f"Минимум {MIN_BET}₽."); return
    u = db_get_user(msg.from_user.id)
    if u["balance"] < amount:
        await msg.answer(f"❌ Недостаточно средств. Баланс: {u['balance']:.2f}₽"); return
    await state.update_data(rou_amount=amount)
    await state.set_state(RouletteState.color)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔴 Красный x1.5", callback_data="rou_color_red")],
        [InlineKeyboardButton(text="⚫ Чёрный x1.5", callback_data="rou_color_black")],
        [InlineKeyboardButton(text="🟢 Зелёный x2", callback_data="rou_color_green")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")],
    ])
    await msg.answer(f"🎰 Ставка: <b>{amount:.2f}₽</b>\n\nВыберите цвет:", reply_markup=kb)

@router.callback_query(RouletteState.color, F.data.startswith("rou_color_"))
async def roulette_color(cq: CallbackQuery, state: FSMContext):
    color = cq.data[len("rou_color_"):]
    data = await state.get_data(); amount = data.get("rou_amount")
    if not amount:
        await cq.answer("Сессия истекла", show_alert=True); return
    await state.update_data(rou_color=color)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Крутить", callback_data="rou_spin")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")],
    ])
    await safe_edit(cq,
        f"🎰 Ставка: <b>{amount:.2f}₽</b>\n"
        f"Цвет: {COLOR_EMOJI[color]} {COLOR_NAME[color]} (x{ROULETTE_MULTS[color]})\n\n"
        f"Нажмите «Крутить»:", reply_markup=kb)
    await cq.answer()

@router.callback_query(F.data == "rou_spin")
async def roulette_spin(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount = data.get("rou_amount"); color = data.get("rou_color")
    if not amount or not color:
        await cq.answer("Сессия истекла", show_alert=True); return
    u = db_get_user(cq.from_user.id)
    if u["balance"] < amount:
        await cq.answer("Недостаточно средств", show_alert=True); return
    db_change_balance(cq.from_user.id, -amount)
    await state.clear()

    frames = ["🔴", "⚫", "🟢", "🔴", "⚫", "🟢", "🔴", "⚫", "🎰"]
    for i, f in enumerate(frames):
        try: await cq.message.edit_text(f"🎰 Крутим...\n\n{f}")
        except: pass
        await asyncio.sleep(0.18 if i < len(frames) - 1 else 0.35)

    choices = list(ROULETTE_WEIGHTS.keys())
    weights = list(ROULETTE_WEIGHTS.values())
    outcome = random.choices(choices, weights=weights, k=1)[0]
    mult = ROULETTE_MULTS[outcome]

    if outcome == color:
        payout = round(amount * mult, 2)
        db_change_balance(cq.from_user.id, payout)
        new_bal = db_get_user(cq.from_user.id)["balance"]
        text = (f"🎉 Выпало: {COLOR_EMOJI[outcome]} {COLOR_NAME[outcome]}\n\n"
                f"Ваш выбор: {COLOR_EMOJI[color]} {COLOR_NAME[color]}\n"
                f"✅ <b>ВЫИГРЫШ: +{payout:.2f}₽</b> (x{mult})\n"
                f"Баланс: <b>{new_bal:.2f}₽</b>")
    else:
        new_bal = db_get_user(cq.from_user.id)["balance"]
        text = (f"😢 Выпало: {COLOR_EMOJI[outcome]} {COLOR_NAME[outcome]}\n\n"
                f"Ваш выбор: {COLOR_EMOJI[color]} {COLOR_NAME[color]}\n"
                f"❌ <b>Проигрыш: -{amount:.2f}₽</b>\n"
                f"Баланс: <b>{new_bal:.2f}₽</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔁 Ещё раз", callback_data="roulette_start")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="back_menu")],
    ])
    try: await cq.message.edit_text(text, reply_markup=kb)
    except: await cq.bot.send_message(cq.from_user.id, text, reply_markup=kb)
    await cq.answer()

# ---------- Rocket ----------
def generate_crash_point():
    r = random.random()
    if r < 0.45:
        return round(random.uniform(1.1, 1.5), 1)
    if r < 0.75:
        return round(random.uniform(1.5, 2.0), 1)
    if r < 0.90:
        return round(random.uniform(2.0, 2.5), 1)
    return round(random.uniform(2.5, 3.0), 1)

@router.callback_query(F.data == "rocket_start")
async def rocket_start(cq: CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(RocketState.amount)
    await safe_edit(cq,
        f"🚀 <b>Ракетка</b>\n\nВведите сумму ставки (мин. {MIN_BET}₽):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")]]))
    await cq.answer()

@router.message(RocketState.amount)
async def rocket_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_BET:
        await msg.answer(f"Минимум {MIN_BET}₽."); return
    u = db_get_user(msg.from_user.id)
    if u["balance"] < amount:
        await msg.answer(f"❌ Недостаточно средств. Баланс: {u['balance']:.2f}₽"); return
    await state.update_data(rocket_bet=amount)
    await state.set_state(None)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 В полёт!", callback_data="rocket_fly")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")],
    ])
    await msg.answer(f"🚀 Ставка: <b>{amount:.2f}₽</b>\n\nНажмите «В полёт» чтобы запустить ракету.", reply_markup=kb)

@router.callback_query(F.data == "rocket_fly")
async def rocket_fly(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount = data.get("rocket_bet")
    if not amount:
        await cq.answer("Сессия истекла", show_alert=True); return
    if cq.from_user.id in rocket_games:
        await cq.answer("У вас уже есть активная игра", show_alert=True); return
    u = db_get_user(cq.from_user.id)
    if u["balance"] < amount:
        await cq.answer("Недостаточно средств", show_alert=True); return

    await cq.answer("Полёт начался!")
    db_change_balance(cq.from_user.id, -amount)
    crash_point = generate_crash_point()
    game = {
        "amount": amount, "mult": 1.0, "crash_point": crash_point,
        "crashed": False, "stopped": False, "finished": False,
    }
    rocket_games[cq.from_user.id] = game
    try:
        message = await cq.message.edit_text(
            f"🚀 <b>1.0x</b>\nСтавка: {amount:.2f}₽",
            reply_markup=stop_kb())
    except:
        message = await cq.bot.send_message(
            cq.from_user.id, f"🚀 <b>1.0x</b>\nСтавка: {amount:.2f}₽", reply_markup=stop_kb())
    await run_rocket_animation(cq.bot, cq.from_user.id, message, game)

@router.callback_query(F.data == "rocket_stop")
async def rocket_stop(cq: CallbackQuery):
    game = rocket_games.get(cq.from_user.id)
    if not game or game.get("finished"):
        await cq.answer("Игра не активна", show_alert=True); return
    game["stopped"] = True
    await cq.answer(f"🛑 Стоп на {game['mult']:.1f}x!")

async def run_rocket_animation(bot, user_id, message, game):
    try:
        while game["mult"] < ROCKET_MAX - 0.001:
            await asyncio.sleep(ROCKET_TICK)
            if game["finished"]: return
            if game["stopped"]:
                game["finished"] = True
                payout = round(game["amount"] * game["mult"], 2)
                db_change_balance(user_id, payout)
                new_bal = db_get_user(user_id)["balance"]
                try:
                    await message.edit_text(
                        f"✅ <b>Вы остановили на {game['mult']:.1f}x</b>\n\n"
                        f"Выигрыш: <b>+{payout:.2f}₽</b>\nБаланс: {new_bal:.2f}₽",
                        reply_markup=rocket_end_kb())
                except: pass
                return
            game["mult"] = round(game["mult"] + ROCKET_STEP, 1)
            if game["mult"] >= game["crash_point"]:
                game["finished"] = True
                new_bal = db_get_user(user_id)["balance"]
                try:
                    await message.edit_text(
                        f"💥 <b>Ракета взорвалась на {game['mult']:.1f}x</b>\n\n"
                        f"Потеряно: <b>-{game['amount']:.2f}₽</b>\nБаланс: {new_bal:.2f}₽",
                        reply_markup=rocket_end_kb())
                except: pass
                return
            try:
                await message.edit_text(
                    f"🚀 <b>{game['mult']:.1f}x</b>\nСтавка: {game['amount']:.2f}₽",
                    reply_markup=stop_kb())
            except: pass
        game["finished"] = True
        payout = round(game["amount"] * ROCKET_MAX, 2)
        db_change_balance(user_id, payout)
        new_bal = db_get_user(user_id)["balance"]
        try:
            await message.edit_text(
                f"🎉 <b>Ракета достигла {ROCKET_MAX}x!</b>\n\n"
                f"Выигрыш: <b>+{payout:.2f}₽</b>\nБаланс: {new_bal:.2f}₽",
                reply_markup=rocket_end_kb())
        except: pass
    finally:
        rocket_games.pop(user_id, None)

# ---------- Upgrader ----------
def upgrader_chance(bet, target):
    return round((bet / target) * (1 - UPGRADER_EDGE) * 100, 1)

@router.callback_query(F.data == "upgrader_start")
async def upgrader_start(cq: CallbackQuery, state: FSMContext):
    await state.clear(); await state.set_state(UpgraderState.amount)
    await safe_edit(cq,
        f"⬆️ <b>Upgrader</b>\n\nШаг 1. Введите сумму ставки (мин. {MIN_BET}₽):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")]]))
    await cq.answer()

@router.message(UpgraderState.amount)
async def upgrader_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_BET:
        await msg.answer(f"Минимум {MIN_BET}₽."); return
    u = db_get_user(msg.from_user.id)
    if u["balance"] < amount:
        await msg.answer(f"❌ Недостаточно средств. Баланс: {u['balance']:.2f}₽"); return
    await state.update_data(upg_bet=amount)
    await state.set_state(UpgraderState.target)
    await msg.answer(f"Шаг 2. Введите желаемую сумму выигрыша (от {int(amount*1.06)+1} до {UPGRADER_MAX_WIN}₽):")

@router.message(UpgraderState.target)
async def upgrader_target(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: target = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    data = await state.get_data(); bet = data.get("upg_bet")
    if not bet:
        await msg.answer("Сессия истекла, начните заново."); await state.clear(); return
    if target <= bet:
        await msg.answer(f"Сумма выигрыша должна быть больше ставки ({bet:.0f}₽)."); return
    if target > UPGRADER_MAX_WIN:
        await msg.answer(f"Максимум {UPGRADER_MAX_WIN}₽."); return
    await state.update_data(upg_target=target)
    await state.set_state(None)
    chance = upgrader_chance(bet, target)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Старт", callback_data="upg_run")],
        [InlineKeyboardButton(text="✏️ Изменить ставку", callback_data="upg_change_bet")],
        [InlineKeyboardButton(text="✏️ Изменить цель", callback_data="upg_change_target")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")],
    ])
    await msg.answer(
        f"⬆️ <b>Готово к запуску</b>\n\n"
        f"Ставка: <b>{bet:.2f}₽</b>\n"
        f"Цель: <b>{target:.2f}₽</b>\n"
        f"Шанс: <b>{chance}%</b>\n\n"
        f"Если выиграете — получите {target:.2f}₽, если проиграете — потеряете {bet:.2f}₽.",
        reply_markup=kb)

@router.callback_query(F.data == "upg_change_bet")
async def upg_change_bet(cq: CallbackQuery, state: FSMContext):
    await state.set_state(UpgraderState.amount)
    await safe_edit(cq, f"Введите новую сумму ставки (мин. {MIN_BET}₽):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")]]))
    await cq.answer()

@router.callback_query(F.data == "upg_change_target")
async def upg_change_target(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data(); bet = data.get("upg_bet")
    if not bet:
        await cq.answer("Сессия истекла", show_alert=True); return
    await state.set_state(UpgraderState.target)
    await safe_edit(cq, f"Введите новую цель (от {int(bet*1.06)+1} до {UPGRADER_MAX_WIN}₽):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_single")]]))
    await cq.answer()

@router.callback_query(F.data == "upg_run")
async def upg_run(cq: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    bet = data.get("upg_bet"); target = data.get("upg_target")
    if not bet or not target:
        await cq.answer("Сессия истекла", show_alert=True); return
    u = db_get_user(cq.from_user.id)
    if u["balance"] < bet:
        await cq.answer("Недостаточно средств", show_alert=True); return
    await cq.answer("Крутим...")
    await state.clear()
    db_change_balance(cq.from_user.id, -bet)
    chance = upgrader_chance(bet, target)
    await run_upgrader_animation(cq.bot, cq.from_user.id, cq.message, bet, target, chance)

async def run_upgrader_animation(bot, user_id, message, bet, target, chance_pct):
    frames = ["🎰", "🔄", "💫", "⭐", "🌟", "💫", "🔄", "🎰", "✨", "🎰"]
    for i, f in enumerate(frames):
        try:
            await message.edit_text(f"{f} Крутим...\n\nЦель: {target:.2f}₽ ({chance_pct}%)")
        except: pass
        await asyncio.sleep(0.22)
    win = random.random() * 100 < chance_pct
    new_bal = db_get_user(user_id)["balance"]
    if win:
        db_change_balance(user_id, target)
        new_bal = db_get_user(user_id)["balance"]
        text = (f"🎉 <b>ВЫИГРЫШ!</b>\n\n"
                f"Ставка: {bet:.2f}₽ → Выигрыш: <b>{target:.2f}₽</b>\n"
                f"Баланс: <b>{new_bal:.2f}₽</b>")
    else:
        text = (f"😢 <b>Проигрыш</b>\n\n"
                f"Потеряно: <b>{bet:.2f}₽</b>\n"
                f"Баланс: <b>{new_bal:.2f}₽</b>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔁 Ещё раз", callback_data="upgrader_start")],
        [InlineKeyboardButton(text="⬅️ В меню", callback_data="back_menu")],
    ])
    try: await message.edit_text(text, reply_markup=kb)
    except: await bot.send_message(user_id, text, reply_markup=kb)

# ==================== PVP MENU ====================
@router.callback_query(F.data == "menu_pvp")
async def menu_pvp(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_edit(cq, "⚔️ <b>Игра 1 на 1</b>\n\nВыберите игру:", reply_markup=pvp_menu_kb())
    await cq.answer()

@router.callback_query(F.data.startswith("pvp_info_"))
async def pvp_info(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    game_type = cq.data[len("pvp_info_"):]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="▶️ Играть", callback_data=f"pvp_play_{game_type}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_pvp")],
    ])
    await safe_edit(cq, INSTRUCTIONS[game_type], reply_markup=kb)
    await cq.answer()

@router.callback_query(F.data.startswith("pvp_play_"))
async def pvp_play(cq: CallbackQuery, state: FSMContext):
    game_type = cq.data[len("pvp_play_"):]
    await state.clear()
    await state.update_data(pvp_game_type=game_type)
    await state.set_state(PvPInvite.opponent)
    await safe_edit(cq, "Введите @username друга для приглашения:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_pvp")]]))
    await cq.answer()

@router.message(PvPInvite.opponent)
async def pvp_opponent(msg: Message, state: FSMContext):
    if not msg.text or not msg.text.startswith("@"):
        await msg.answer("Введите @username."); return
    uname = msg.text.strip()[1:]
    opp = db_get_user_by_username(uname)
    if not opp:
        await msg.answer("Пользователь не найден в боте."); return
    if opp["user_id"] == msg.from_user.id:
        await msg.answer("Нельзя играть с собой."); return
    data = await state.get_data()
    game_type = data.get("pvp_game_type", "rps")
    iid = uuid.uuid4().hex[:8]
    invites[iid] = {
        "game": game_type,
        "p1": msg.from_user.id,
        "p1_name": msg.from_user.username,
        "p2": opp["user_id"],
    }
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Согласиться", callback_data=f"pvp_ok_{iid}")],
        [InlineKeyboardButton(text="❌ Отказаться", callback_data=f"pvp_no_{iid}")],
    ])
    try:
        await msg.bot.send_message(
            opp["user_id"],
            f"⚔️ Вас приглашает @{msg.from_user.username} сыграть в игру!",
            reply_markup=kb)
        await msg.answer("✅ Приглашение отправлено.", reply_markup=main_menu_kb())
    except Exception as e:
        await msg.answer(f"Ошибка отправки: {e}")
    await state.clear()

@router.callback_query(F.data.startswith("pvp_no_"))
async def pvp_decline(cq: CallbackQuery):
    iid = cq.data[len("pvp_no_"):]; inv = invites.pop(iid, None)
    if not inv:
        await cq.answer("Недействительно", show_alert=True); return
    try: await cq.bot.send_message(inv["p1"], f"❌ @{cq.from_user.username} отказался.")
    except: pass
    await cq.message.edit_text("Вы отказались."); await cq.answer()

@router.callback_query(F.data.startswith("pvp_ok_"))
async def pvp_accept(cq: CallbackQuery):
    iid = cq.data[len("pvp_ok_"):]; inv = invites.get(iid)
    if not inv:
        await cq.answer("Недействительно", show_alert=True); return
    await cq.message.edit_text("✅ Вы согласились! Ожидайте установки ставки.")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💰 Установить ставку", callback_data=f"pvp_bet_{iid}")]])
    try: await cq.bot.send_message(inv["p1"], f"✅ @{cq.from_user.username} согласился! Установите ставку:", reply_markup=kb)
    except: pass
    await cq.answer()

@router.callback_query(F.data.startswith("pvp_bet_"))
async def pvp_bet_start(cq: CallbackQuery, state: FSMContext):
    iid = cq.data[len("pvp_bet_"):]; inv = invites.get(iid)
    if not inv or inv["p1"] != cq.from_user.id:
        await cq.answer("Ошибка", show_alert=True); return
    await state.update_data(pvp_iid=iid, pvp_game_type=inv["game"])
    await state.set_state(PvPBet.amount)
    await cq.message.answer(f"💰 Введите сумму ставки (мин. {MIN_PVP_BET}₽):"); await cq.answer()

@router.message(PvPBet.amount)
async def pvp_bet_amount(msg: Message, state: FSMContext):
    if not msg.text or msg.text.startswith("/"):
        await msg.answer("Введите сумму или /cancel."); return
    try: amount = float(msg.text.replace(",", ".").strip())
    except: await msg.answer("Введите число."); return
    if amount < MIN_PVP_BET:
        await msg.answer(f"Минимум {MIN_PVP_BET}₽."); return
    data = await state.get_data()
    iid = data.get("pvp_iid"); game_type = data.get("pvp_game_type", "rps")
    inv = invites.pop(iid, None)
    if not inv:
        await msg.answer("Приглашение истекло."); await state.clear(); return
    p1 = db_get_user(inv["p1"]); p2 = db_get_user(inv["p2"])
    if not p1 or not p2:
        await msg.answer("Игрок не найден."); await state.clear(); return
    if p1["balance"] < amount or p2["balance"] < amount:
        await msg.answer(f"❌ У кого-то недостаточно {amount:.2f}₽."); await state.clear(); return
    await state.clear()
    if game_type == "rps":
        await start_pvp_game(msg.bot, inv["p1"], inv["p2"], amount)
    elif game_type == "coin":
        await start_coin_game(msg.bot, inv["p1"], inv["p2"], amount)
    elif game_type == "buckshot":
        await start_buckshot_game(msg.bot, inv["p1"], inv["p2"], amount)

# ==================== PVP: RPS ====================
RPS_EMOJI = {"rock": "✊ Камень", "scissors": "✌️ Ножницы", "paper": "✋ Бумага"}

def rps_winner(c1, c2):
    if c1 == c2: return 0
    if (c1 == "rock" and c2 == "scissors") or (c1 == "scissors" and c2 == "paper") or (c1 == "paper" and c2 == "rock"):
        return 1
    return 2

async def send_round_kb(bot, gid, uid):
    game = active_games[gid]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✊ Камень", callback_data=f"rps_{gid}_{game['round']}_rock")],
        [InlineKeyboardButton(text="✌️ Ножницы", callback_data=f"rps_{gid}_{game['round']}_scissors")],
        [InlineKeyboardButton(text="✋ Бумага", callback_data=f"rps_{gid}_{game['round']}_paper")],
    ])
    text = (f"Раунд {game['round']}\nСчёт: {game['p1_wins']} : {game['p2_wins']}\n"
            f"Ставка: {game['bet']:.2f}₽\n\nВыберите за 5 секунд:")
    try:
        old = game["msg_ids"].get(uid)
        if old:
            try: await bot.delete_message(uid, old)
            except: pass
        m = await bot.send_message(uid, text, reply_markup=kb)
        game["msg_ids"][uid] = m.message_id
    except Exception as e:
        logging.warning(f"send_round_kb: {e}")

async def start_round(bot, gid):
    game = active_games.get(gid)
    if not game: return
    game["round"] += 1; game["p1_choice"] = None; game["p2_choice"] = None; game["resolved"] = False
    for uid in (game["p1"], game["p2"]):
        await send_round_kb(bot, gid, uid)
    rn = game["round"]
    game["task"] = asyncio.create_task(round_timeout(bot, gid, rn))

async def round_timeout(bot, gid, rn):
    try: await asyncio.sleep(5)
    except asyncio.CancelledError: return
    game = active_games.get(gid)
    if not game or game["round"] != rn or game.get("resolved"): return
    await resolve_round(bot, gid)

async def resolve_round(bot, gid):
    game = active_games.get(gid)
    if not game or game.get("resolved"): return
    game["resolved"] = True
    if game.get("task"):
        try: game["task"].cancel()
        except: pass
        game["task"] = None
    c1, c2 = game["p1_choice"], game["p2_choice"]
    if c1 and c2:
        if c1 == c2:
            try: await bot.send_message(game["p1"], f"🤝 Ничья ({RPS_EMOJI[c1]}). Раунд не считается.")
            except: pass
            try: await bot.send_message(game["p2"], f"🤝 Ничья ({RPS_EMOJI[c2]}). Раунд не считается.")
            except: pass
            await asyncio.sleep(0.5); await start_round(bot, gid); return
        w = rps_winner(c1, c2)
        if w == 1: game["p1_wins"] += 1
        else: game["p2_wins"] += 1
        try: await bot.send_message(game["p1"], f"Вы — {RPS_EMOJI[c1]}, соперник — {RPS_EMOJI[c2]}. {'✅ Выиграли' if w==1 else '❌ Проиграли'}")
        except: pass
        try: await bot.send_message(game["p2"], f"Вы — {RPS_EMOJI[c2]}, соперник — {RPS_EMOJI[c1]}. {'✅ Выиграли' if w==2 else '❌ Проиграли'}")
        except: pass
    elif c1:
        game["p1_wins"] += 1
        try: await bot.send_message(game["p1"], "⏱️ Соперник не успел. Раунд ваш.")
        except: pass
        try: await bot.send_message(game["p2"], "⏱️ Время вышло. Раунд соперника.")
        except: pass
    elif c2:
        game["p2_wins"] += 1
        try: await bot.send_message(game["p2"], "⏱️ Соперник не успел. Раунд ваш.")
        except: pass
        try: await bot.send_message(game["p1"], "⏱️ Время вышло. Раунд соперника.")
        except: pass
    else:
        try: await bot.send_message(game["p1"], "⏱️ Никто не выбрал. Повтор.")
        except: pass
        try: await bot.send_message(game["p2"], "⏱️ Никто не выбрал. Повтор.")
        except: pass
        await asyncio.sleep(0.5); await start_round(bot, gid); return
    await finish_round(bot, gid)

async def finish_round(bot, gid):
    game = active_games.get(gid)
    if not game: return
    if game["p1_wins"] >= 5 or game["p2_wins"] >= 5:
        winner = game["p1"] if game["p1_wins"] > game["p2_wins"] else game["p2"]
        loser = game["p2"] if winner == game["p1"] else game["p1"]
        payout = round(game["bet"] * 2, 2)
        db_change_balance(winner, payout)
        for uid in (game["p1"], game["p2"]):
            try: await bot.delete_message(uid, game["msg_ids"][uid])
            except: pass
        try: await bot.send_message(winner, f"🏆 ПОБЕДА!\nСчёт: {game['p1_wins']}:{game['p2_wins']}\nВыигрыш: +{payout:.2f}₽")
        except: pass
        try: await bot.send_message(loser, f"😢 Вы проиграли.\nСчёт: {game['p1_wins']}:{game['p2_wins']}\nПотеря: -{game['bet']:.2f}₽")
        except: pass
        del active_games[gid]
    else:
        await asyncio.sleep(0.5); await start_round(bot, gid)

async def start_pvp_game(bot, p1, p2, bet):
    db_change_balance(p1, -bet); db_change_balance(p2, -bet)
    gid = uuid.uuid4().hex[:8]
    active_games[gid] = {
        "gid": gid, "p1": p1, "p2": p2, "bet": bet,
        "p1_wins": 0, "p2_wins": 0,
        "p1_choice": None, "p2_choice": None,
        "msg_ids": {}, "task": None, "round": 0, "resolved": False,
    }
    try: await bot.send_message(p1, f"🎮 Игра началась! Ставка: {bet:.2f}₽")
    except: pass
    try: await bot.send_message(p2, f"🎮 Игра началась! Ставка: {bet:.2f}₽")
    except: pass
    await start_round(bot, gid)

@router.callback_query(F.data.startswith("rps_"))
async def rps_choice(cq: CallbackQuery):
    parts = cq.data.split("_")
    if len(parts) != 4:
        await cq.answer("Ошибка"); return
    _, gid, rn_s, choice = parts
    rn = int(rn_s); game = active_games.get(gid)
    if not game:
        await cq.answer("Игра не найдена", show_alert=True); return
    if cq.from_user.id not in (game["p1"], game["p2"]):
        await cq.answer("Не ваша игра", show_alert=True); return
    if game["round"] != rn or game.get("resolved"):
        await cq.answer("Раунд уже завершён", show_alert=True); return
    if cq.from_user.id == game["p1"]:
        if game["p1_choice"]:
            await cq.answer("Вы уже выбрали"); return
        game["p1_choice"] = choice
    else:
        if game["p2_choice"]:
            await cq.answer("Вы уже выбрали"); return
        game["p2_choice"] = choice
    await cq.answer(f"Принято: {RPS_EMOJI[choice]} ✅")
    if game["p1_choice"] and game["p2_choice"]:
        await resolve_round(cq.bot, gid)

# ==================== PVP: COIN ====================
async def start_coin_game(bot, p1, p2, bet):
    db_change_balance(p1, -bet); db_change_balance(p2, -bet)
    gid = uuid.uuid4().hex[:8]
    chooser = random.choice([p1, p2])
    coin_games[gid] = {
        "gid": gid, "p1": p1, "p2": p2, "bet": bet,
        "chooser": chooser, "choice": None,
    }
    try: await bot.send_message(p1, f"🪙 Игра началась! Ставка: {bet:.2f}₽")
    except: pass
    try: await bot.send_message(p2, f"🪙 Игра началась! Ставка: {bet:.2f}₽")
    except: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🦅 Орёл", callback_data=f"coin_pick_{gid}_heads")],
        [InlineKeyboardButton(text="🪙 Решка", callback_data=f"coin_pick_{gid}_tails")],
    ])
    try:
        await bot.send_message(chooser, "🎲 Вы выбираете сторону монеты:", reply_markup=kb)
    except: pass

@router.callback_query(F.data.startswith("coin_pick_"))
async def coin_pick(cq: CallbackQuery):
    parts = cq.data.split("_")
    gid = parts[2]; choice = parts[3]
    game = coin_games.get(gid)
    if not game:
        await cq.answer("Игра не найдена", show_alert=True); return
    if cq.from_user.id != game["chooser"]:
        await cq.answer("Не ваш выбор", show_alert=True); return
    if game["choice"]:
        await cq.answer("Уже выбрано"); return
    game["choice"] = choice
    label = "🦅 Орёл" if choice == "heads" else "🪙 Решка"
    try: await cq.message.edit_text(f"Вы выбрали: {label}. Подбрасываем...")
    except: pass
    await cq.answer()
    for i in range(6):
        emoji = "🦅" if i % 2 == 0 else "🪙"
        try: await cq.message.edit_text(f"{emoji} Монета в воздухе...")
        except: pass
        await asyncio.sleep(0.3)
    result = random.choice(["heads", "tails"])
    winner = game["chooser"] if result == game["choice"] else (game["p1"] if game["chooser"] == game["p2"] else game["p2"])
    loser = game["p1"] if winner == game["p2"] else game["p2"]
    payout = round(game["bet"] * 2, 2)
    db_change_balance(winner, payout)
    res_label = "🦅 Орёл" if result == "heads" else "🪙 Решка"
    try: await cq.message.edit_text(f"Результат: {res_label}")
    except: pass
    try:
        await cq.bot.send_message(winner, f"🏆 Вы победили!\nСторона: {res_label}\n+{payout:.2f}₽")
    except: pass
    try:
        await cq.bot.send_message(loser, f"😢 Вы проиграли.\nСторона: {res_label}\n-{game['bet']:.2f}₽")
    except: pass
    del coin_games[gid]

# ==================== PVP: BUCKSHOT ====================
async def start_buckshot_game(bot, p1, p2, bet):
    db_change_balance(p1, -bet); db_change_balance(p2, -bet)
    gid = uuid.uuid4().hex[:8]
    shooter = random.choice([p1, p2])
    buckshot_games[gid] = {
        "gid": gid, "p1": p1, "p2": p2, "bet": bet,
        "p1_wins": 0, "p2_wins": 0,
        "shooter": shooter, "shells": [],
        "live_count": 0, "blank_count": 0, "total_shells": 0,
    }
    try: await bot.send_message(p1, f"🔫 Back Shot Roulette началась! Ставка: {bet:.2f}₽")
    except: pass
    try: await bot.send_message(p2, f"🔫 Back Shot Roulette началась! Ставка: {bet:.2f}₽")
    except: pass
    await load_buckshot_batch(bot, gid)
    await prompt_buckshot(bot, gid)

async def load_buckshot_batch(bot, gid):
    game = buckshot_games.get(gid)
    if not game: return
    total = random.randint(3, 5)
    live = random.randint(1, total - 1)
    blank = total - live
    shells = ["live"] * live + ["blank"] * blank
    random.shuffle(shells)
    game["shells"] = shells
    game["live_count"] = live
    game["blank_count"] = blank
    game["total_shells"] = total
    text = (f"🔫 <b>Новый барабан!</b>\n\n"
            f"⚔️ Боевых: <b>{live}</b>\n"
            f"💨 Холостых: <b>{blank}</b>\n"
            f"Всего: {total}\n\n"
            f"<i>Порядок неизвестен. Барабан заряжен через 3 секунды...</i>")
    for uid in (game["p1"], game["p2"]):
        try: await bot.send_message(uid, text)
        except: pass
    await asyncio.sleep(3)
    for uid in (game["p1"], game["p2"]):
        try: await bot.send_message(uid, f"▶️ Играем! Ход: {'ваш' if uid == game['shooter'] else 'соперника'}")
        except: pass

async def prompt_buckshot(bot, gid):
    game = buckshot_games.get(gid)
    if not game: return
    shooter = game["shooter"]
    opponent = game["p2"] if shooter == game["p1"] else game["p1"]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 В себя", callback_data=f"bs_self_{gid}")],
        [InlineKeyboardButton(text="🎯 В противника", callback_data=f"bs_opp_{gid}")],
    ])
    score = f"{game['p1_wins']}:{game['p2_wins']}"
    try:
        await bot.send_message(shooter,
            f"🎯 <b>Ваш ход!</b>\nСчёт: {score}\nСтволов в барабане: {len(game['shells'])}\n\nКуда стреляем?",
            reply_markup=kb)
    except: pass
    try:
        await bot.send_message(opponent,
            f"⏳ Ход соперника...\nСчёт: {score}\nСтволов в барабане: {len(game['shells'])}")
    except: pass

@router.callback_query(F.data.startswith("bs_self_") | F.data.startswith("bs_opp_"))
async def buckshot_shoot(cq: CallbackQuery):
    is_self = cq.data.startswith("bs_self_")
    gid = cq.data.split("_")[-1]
    game = buckshot_games.get(gid)
    if not game:
        await cq.answer("Игра не найдена", show_alert=True); return
    if cq.from_user.id != game["shooter"]:
        await cq.answer("Не ваш ход", show_alert=True); return
    if not game["shells"]:
        await cq.answer("Барабан пуст, подождите загрузки", show_alert=True); return

    shell = game["shells"].pop(0)
    shooter_uid = cq.from_user.id
    opponent_uid = game["p1"] if shooter_uid == game["p2"] else game["p2"]
    shell_name = "боевой" if shell == "live" else "холостой"
    aim_name = "себя" if is_self else "противника"
    await cq.answer(f"Выстрел в {aim_name}: {shell_name}")
    try: await cq.message.edit_text(f"🔫 Выстрел в {aim_name}: <b>{shell_name}</b>")
    except: pass

    if is_self and shell == "blank":
        try: await cq.bot.send_message(shooter_uid, "💨 Пусто! Вы получаете ещё один ход.")
        except: pass
        try: await cq.bot.send_message(opponent_uid, f"🔫 Соперник выстрелил в себя — {shell_name}. Ход остаётся у него.")
        except: pass
        if not game["shells"]:
            await load_buckshot_batch(cq.bot, gid)
        await prompt_buckshot(cq.bot, gid)
        return

    if is_self and shell == "live":
        if shooter_uid == game["p1"]: game["p2_wins"] += 1
        else: game["p1_wins"] += 1
        try: await cq.bot.send_message(shooter_uid, "💥 Вы выстрелили в себя боевым! Раунд за противником.")
        except: pass
        try: await cq.bot.send_message(opponent_uid, "💥 Соперник выстрелил в себя — боевой! Раунд ваш.")
        except: pass
    elif not is_self and shell == "live":
        if shooter_uid == game["p1"]: game["p1_wins"] += 1
        else: game["p2_wins"] += 1
        try: await cq.bot.send_message(shooter_uid, "💥 Боевой в противника! Раунд ваш.")
        except: pass
        try: await cq.bot.send_message(opponent_uid, "💥 Соперник выстрелил в вас — боевой! Раунд за ним.")
        except: pass
    else:  # opp_blank
        try: await cq.bot.send_message(shooter_uid, "💨 Пусто. Ход переходит противнику.")
        except: pass
        try: await cq.bot.send_message(opponent_uid, f"🔫 Соперник выстрелил в вас — {shell_name}. Ваш ход.")
        except: pass

    # Check win
    if game["p1_wins"] >= BUCKSHOT_WIN_TARGET or game["p2_wins"] >= BUCKSHOT_WIN_TARGET:
        winner = game["p1"] if game["p1_wins"] >= BUCKSHOT_WIN_TARGET else game["p2"]
        loser = game["p2"] if winner == game["p1"] else game["p1"]
        payout = round(game["bet"] * 2, 2)
        db_change_balance(winner, payout)
        score = f"{game['p1_wins']}:{game['p2_wins']}"
        try: await cq.bot.send_message(winner, f"🏆 ПОБЕДА! Счёт: {score}\n+{payout:.2f}₽")
        except: pass
        try: await cq.bot.send_message(loser, f"😢 Поражение. Счёт: {score}\n-{game['bet']:.2f}₽")
        except: pass
        del buckshot_games[gid]
        return

    # Next turn
    game["shooter"] = opponent_uid
    if not game["shells"]:
        await load_buckshot_batch(cq.bot, gid)
    await prompt_buckshot(cq.bot, gid)

# ==================== START ====================
async def main():
    logging.basicConfig(level=logging.INFO)
    db_init()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    print("✅ Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("Остановлено")
