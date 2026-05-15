"""
╔══════════════════════════════════════════════════════╗
║          🎬  ZRUX STREAMING BOT  v2.0                ║
║  Force-Sub · Points · Referral · Stock · Withdraw    ║
║  Gift Codes · Admin Panel · Broadcast · Proofs       ║
║  Cooldown · Pending Queue · Ban/Unban · Logs         ║
╚══════════════════════════════════════════════════════╝

  Install:  pip install pyTelegramBotAPI==4.18.0
  Run:      python bot.py

  ⚠️  Fill every value in the CONFIG block before running!
"""

import telebot
from telebot import types
import sqlite3, time, datetime, random, string

# ╔══════════════════════════════════════╗
# ║           ⚙️  CONFIG                ║
# ╚══════════════════════════════════════╝
BOT_TOKEN     = "7244848756:AAG7BwUgKrDisY3SN435qI2TLyI1LXLz4RI"        # from @BotFather
OWNER_ID      = 6066102279               # your numeric Telegram ID (int)
LOG_CHANNEL   = -1002368843413          # log/report channel id (bot must be admin)
PROOF_CHANNEL = -1002368843413         # proof channel id      (bot must be admin)

# Channels users MUST join before earning points / withdrawing (no @)
FORCE_SUB_CHANNELS = [
    "SharkToonsIndia",
    "SharkToonsIndia",
]
# ══════════════════════════════════════

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ──────────────────────────────────────
#  DATABASE
# ──────────────────────────────────────
DB_PATH = "zrux.db"

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    c = db()
    c.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS users (
        uid         INTEGER PRIMARY KEY,
        username    TEXT    DEFAULT '',
        points      INTEGER DEFAULT 0,
        balance     REAL    DEFAULT 0.0,
        referred_by INTEGER DEFAULT NULL,
        joined_at   TEXT,
        banned      INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS referrals (
        uid   INTEGER PRIMARY KEY,
        count INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS cooldowns (
        uid       INTEGER PRIMARY KEY,
        last_earn INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS services (
        name        TEXT PRIMARY KEY,
        points_cost INTEGER DEFAULT 3,
        delivery    TEXT    DEFAULT 'instant',
        description TEXT    DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS stock (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        service    TEXT,
        credential TEXT,
        added_by   INTEGER,
        added_at   TEXT,
        taken      INTEGER DEFAULT 0,
        taken_by   INTEGER DEFAULT NULL
    );
    CREATE TABLE IF NOT EXISTS codes (
        code       TEXT PRIMARY KEY,
        points     INTEGER,
        max_uses   INTEGER,
        uses       INTEGER DEFAULT 0,
        created_by INTEGER,
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS redeemed (
        uid  INTEGER,
        code TEXT,
        PRIMARY KEY (uid, code)
    );
    CREATE TABLE IF NOT EXISTS pending_withdraw (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        uid          INTEGER,
        service      TEXT,
        email        TEXT,
        requested_at TEXT,
        status       TEXT DEFAULT 'pending'
    );
    CREATE TABLE IF NOT EXISTS settings (
        key   TEXT PRIMARY KEY,
        value TEXT
    );
    """)
    for k, v in {
        "cooldown_minutes":    "10",
        "points_per_referral": "1",
        "owner_id":            str(OWNER_ID),
        "maintenance":         "0",
    }.items():
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k, v))
    c.commit(); c.close()

init_db()

# ──────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────
def get_cfg(k, d=""): 
    c = db(); r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone(); c.close()
    return r["value"] if r else d

def set_cfg(k, v):
    c = db(); c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, str(v))); c.commit(); c.close()

def ensure_user(uid, uname):
    c = db()
    c.execute("INSERT OR IGNORE INTO users (uid,username,joined_at) VALUES (?,?,?)",
              (uid, uname or "", datetime.datetime.now().isoformat()))
    c.commit(); c.close()

def get_user(uid):
    c = db(); r = c.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone(); c.close()
    return dict(r) if r else None

def get_pts(uid):
    u = get_user(uid); return u["points"] if u else 0

def add_pts(uid, n):
    c = db(); c.execute("UPDATE users SET points=points+? WHERE uid=?", (n,uid)); c.commit(); c.close()

def deduct_pts(uid, n):
    c = db(); c.execute("UPDATE users SET points=MAX(0,points-?) WHERE uid=?", (n,uid)); c.commit(); c.close()

def is_banned(uid):
    u = get_user(uid); return bool(u and u["banned"])

def is_admin(uid):
    return uid == OWNER_ID or str(uid) == get_cfg("owner_id", str(OWNER_ID))

def get_ref_count(uid):
    c = db(); r = c.execute("SELECT count FROM referrals WHERE uid=?", (uid,)).fetchone(); c.close()
    return r["count"] if r else 0

def ulink(uid, uname):
    return f"@{uname}" if uname else f'<a href="tg://user?id={uid}">{uid}</a>'

def now_str(): return datetime.datetime.now().strftime("%d/%m/%Y, %I:%M:%S %p")

def fmt_time(s):
    m, sec = divmod(int(s), 60); return f"{m}m {sec}s"

# Cooldown
def check_cooldown(uid):
    mins = int(get_cfg("cooldown_minutes","10"))
    c = db(); r = c.execute("SELECT last_earn FROM cooldowns WHERE uid=?", (uid,)).fetchone(); c.close()
    if not r: return False, 0
    elapsed = int(time.time()) - r["last_earn"]; limit = mins*60
    return (True, limit-elapsed) if elapsed < limit else (False, 0)

def set_cooldown(uid):
    c = db(); c.execute("INSERT OR REPLACE INTO cooldowns VALUES (?,?)", (uid,int(time.time()))); c.commit(); c.close()

# Guard
def guard(uid, uname=None):
    if uname: ensure_user(uid, uname)
    if is_banned(uid):
        bot.send_message(uid, "🚫 <b>You are banned.</b> Contact support.")
        return True
    if get_cfg("maintenance") == "1" and not is_admin(uid):
        bot.send_message(uid, "🔧 <b>Bot under maintenance.</b> Please wait.")
        return True
    return False

# Force-sub
def check_force_sub(uid):
    missing = []
    for ch in FORCE_SUB_CHANNELS:
        cid = f"@{ch}" if not str(ch).startswith("-") else ch
        try:
            m = bot.get_chat_member(cid, uid)
            if m.status in ("left","kicked","banned"): missing.append(ch)
        except: missing.append(ch)
    return missing

def force_sub_kb():
    kb = types.InlineKeyboardMarkup(row_width=1)
    for ch in FORCE_SUB_CHANNELS:
        kb.add(types.InlineKeyboardButton(f"📢 Join @{ch}", url=f"https://t.me/{ch}"))
    kb.add(types.InlineKeyboardButton("✅ I Joined All Channels!", callback_data="verify_sub"))
    return kb

# Menus
def main_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add("💰 Balance", "👥 Refer & Earn")
    kb.add("🛒 Withdraw", "🎁 Gift Code")
    kb.add("📦 Stock", "📸 Proofs")
    kb.add("🆘 Support")
    return kb

def admin_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add("📦 Add Stock",    "🎁 Create Code")
    kb.add("📢 Broadcast",   "📊 Statistics")
    kb.add("⚙️ Settings",    "🛍️ Services")
    kb.add("⏳ Pending",     "🎟️ List Codes")
    kb.add("🚫 Ban User",    "✅ Unban User")
    kb.add("🏠 User Menu")
    return kb

# ══════════════════════════════════════════════
#  /start
# ══════════════════════════════════════════════
@bot.message_handler(commands=["start"])
def cmd_start(msg):
    uid = msg.from_user.id; uname = msg.from_user.username or ""
    ensure_user(uid, uname)
    if guard(uid): return
    # Force-sub gate
    missing = check_force_sub(uid)
    if missing:
        bot.send_message(uid,
            "╔══════════════════════════╗\n"
            "║  🔐  <b>JOIN TO CONTINUE</b>   ║\n"
            "╚══════════════════════════╝\n\n"
            "⚠️ Join <b>all</b> required channels\n"
            "before using this bot.\n\n"
            "👇 Join each, then tap\n<b>✅ I Joined All Channels!</b>",
            reply_markup=force_sub_kb())
        return
    # Referral credit (first-time only)
    parts = msg.text.split()
    if len(parts) > 1:
        try:
            ref_id = int(parts[1])
            if ref_id != uid:
                c = db()
                row = c.execute("SELECT referred_by FROM users WHERE uid=?", (uid,)).fetchone()
                if row and row["referred_by"] is None:
                    ppr = int(get_cfg("points_per_referral","1"))
                    c.execute("UPDATE users SET referred_by=? WHERE uid=?", (ref_id,uid))
                    c.execute("UPDATE users SET points=points+? WHERE uid=?", (ppr,ref_id))
                    c.execute("INSERT OR IGNORE INTO referrals VALUES (?,0)", (ref_id,))
                    c.execute("UPDATE referrals SET count=count+1 WHERE uid=?", (ref_id,))
                    c.commit(); c.close()
                    try: bot.send_message(ref_id,
                        f"🎉 <b>New Referral!</b>\n\n"
                        f"👤 Someone joined via your link!\n"
                        f"💎 +{ppr} point(s) added!")
                    except: pass
                else: c.close()
        except: pass
    bot.send_message(uid,
        "╔═══════════════════════════╗\n"
        "║  🎬  <b>ZRUX STREAMING BOT</b>  ║\n"
        "╚═══════════════════════════╝\n\n"
        f"👋 Welcome, <b>{msg.from_user.first_name}</b>!\n\n"
        "🌟 <b>How it works:</b>\n"
        "┣ 👥 Refer friends → earn points\n"
        "┣ 🎁 Redeem gift codes → earn points\n"
        "┗ 🛒 Spend points to get accounts!\n\n"
        "📌 Use the menu below to get started.",
        reply_markup=main_kb())

@bot.callback_query_handler(func=lambda c: c.data == "verify_sub")
def cb_verify(call):
    uid = call.from_user.id
    missing = check_force_sub(uid)
    if missing:
        bot.answer_callback_query(call.id, f"❌ Still not joined: {', '.join(missing)}", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "✅ Verified! Welcome!", show_alert=False)
        try: bot.delete_message(uid, call.message.message_id)
        except: pass
        class _F: text="/start"; from_user=call.from_user
        cmd_start(_F())

# ══════════════════════════════════════════════
#  💰 BALANCE
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="💰 Balance")
def balance(msg):
    uid = msg.from_user.id
    if guard(uid, msg.from_user.username): return
    if check_force_sub(uid):
        bot.send_message(uid,"⚠️ Join all channels first!", reply_markup=force_sub_kb()); return
    u = get_user(uid)
    bot.send_message(uid,
        "╔══════════════════════════╗\n"
        "║      💰 <b>YOUR WALLET</b>      ║\n"
        "╚══════════════════════════╝\n\n"
        f"💎 <b>Points   :</b>  {u['points']}\n"
        f"💵 <b>Balance  :</b>  ₹{u['balance']:.2f}\n"
        f"👥 <b>Referrals:</b>  {get_ref_count(uid)}\n\n"
        "💡 Refer more friends to earn more points!")

# ══════════════════════════════════════════════
#  👥 REFER & EARN
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="👥 Refer & Earn")
def refer(msg):
    uid = msg.from_user.id
    if guard(uid, msg.from_user.username): return
    if check_force_sub(uid):
        bot.send_message(uid,"⚠️ Join all channels first!", reply_markup=force_sub_kb()); return
    ppr  = get_cfg("points_per_referral","1")
    link = f"https://t.me/{bot.get_me().username}?start={uid}"
    kb   = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("📤 Share My Link", switch_inline_query=f"🎬 Get free accounts! {link}"))
    bot.send_message(uid,
        "╔════════════════════════════╗\n"
        "║    👥 <b>REFERRAL PROGRAM</b>   ║\n"
        "╚════════════════════════════╝\n\n"
        f"🔗 <b>Your Link:</b>\n<code>{link}</code>\n\n"
        f"💎 Earn <b>{ppr} point(s)</b> per friend!\n"
        f"👥 <b>Your Referrals:</b> {get_ref_count(uid)}\n\n"
        "⚠️ Points credited only after your\n"
        "friend joins <b>all</b> required channels.",
        reply_markup=kb)

# ══════════════════════════════════════════════
#  🛒 WITHDRAW
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="🛒 Withdraw")
def withdraw_menu(msg):
    uid = msg.from_user.id
    if guard(uid, msg.from_user.username): return
    if check_force_sub(uid):
        bot.send_message(uid,"⚠️ Join all channels first!", reply_markup=force_sub_kb()); return
    c = db()
    svcs = c.execute("SELECT name,points_cost,delivery,description FROM services").fetchall(); c.close()
    if not svcs:
        bot.send_message(uid,
            "╔══════════════════════╗\n"
            "║   🛒 <b>WITHDRAW</b>    ║\n"
            "╚══════════════════════╝\n\n"
            "😔 No services available.\nCheck back later!"); return
    kb = types.InlineKeyboardMarkup(row_width=1)
    for s in svcs:
        icon = "⚡" if s["delivery"]=="instant" else "📧"
        kb.add(types.InlineKeyboardButton(
            f"🎬 {s['name']}  {icon}  💎 {s['points_cost']} pts",
            callback_data=f"svc:{s['name']}"))
    bot.send_message(uid,
        "╔══════════════════════════╗\n"
        "║    🛒 <b>WITHDRAW MENU</b>   ║\n"
        "╚══════════════════════════╝\n\n"
        "⚡ Instant  |  📧 Manual\n\n"
        "👇 Choose a service:", reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("svc:"))
def cb_svc(call):
    uid  = call.from_user.id; name = call.data[4:]
    c = db(); svc = c.execute("SELECT * FROM services WHERE name=?", (name,)).fetchone(); c.close()
    if not svc: bot.answer_callback_query(call.id,"❌ Not found.",show_alert=True); return
    pts  = get_pts(uid); cost = svc["points_cost"]
    icon = "⚡ Instant" if svc["delivery"]=="instant" else "📧 Manual – owner activates"
    kb   = types.InlineKeyboardMarkup(row_width=2)
    if pts >= cost:
        kb.add(types.InlineKeyboardButton("✅ Confirm",callback_data=f"confirm:{name}"),
               types.InlineKeyboardButton("❌ Cancel", callback_data="cancel_w"))
    else:
        kb.add(types.InlineKeyboardButton("❌ Not Enough Points",callback_data="cancel_w"))
    bot.edit_message_text(
        f"╔════════════════════════╗\n"
        f"║  🎬 <b>{name}</b>\n"
        f"╚════════════════════════╝\n\n"
        f"📝 {svc['description'] or 'No description'}\n\n"
        f"💎 <b>Cost    :</b> {cost} pts\n"
        f"🚀 <b>Delivery:</b> {icon}\n"
        f"💰 <b>Your pts:</b> {pts}\n\n"
        f"{'✅ You can afford this!' if pts>=cost else '❌ Not enough points!'}\n\n"
        "⚠️ Points deducted on confirm.\nFor issues contact owner.",
        call.message.chat.id, call.message.message_id, reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data=="cancel_w")
def cb_cancel(call):
    bot.edit_message_text("❌ <b>Withdrawal cancelled.</b>",call.message.chat.id,call.message.message_id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("confirm:"))
def cb_confirm(call):
    uid  = call.from_user.id; name = call.data[8:]
    c = db(); svc = c.execute("SELECT * FROM services WHERE name=?", (name,)).fetchone()
    if not svc: bot.answer_callback_query(call.id,"❌ Gone.",show_alert=True); c.close(); return
    cost = svc["points_cost"]; pts = get_pts(uid)
    if pts < cost: bot.answer_callback_query(call.id,"❌ Not enough points!",show_alert=True); c.close(); return
    if svc["delivery"] == "instant":
        item = c.execute("SELECT id,credential FROM stock WHERE service=? AND taken=0 LIMIT 1",(name,)).fetchone()
        if not item:
            c.close()
            bot.edit_message_text(
                "╔══════════════════════╗\n"
                "║   ❌ <b>OUT OF STOCK</b>  ║\n"
                "╚══════════════════════╝\n\n"
                "😔 No accounts right now.\nTry again later!",
                call.message.chat.id,call.message.message_id); return
        c.execute("UPDATE stock SET taken=1,taken_by=? WHERE id=?",(uid,item["id"]))
        c.execute("UPDATE users SET points=MAX(0,points-?) WHERE uid=?",(cost,uid))
        c.commit(); c.close()
        bot.edit_message_text(
            f"╔═══════════════════════════╗\n"
            f"║  ✅ <b>WITHDRAWAL SUCCESS!</b>  ║\n"
            f"╚═══════════════════════════╝\n\n"
            f"🎬 <b>Service :</b> {name}\n"
            f"💳 <b>Account :</b>\n<code>{item['credential']}</code>\n\n"
            f"💎 <b>Deducted:</b> {cost} pts\n\n"
            "⚠️ For issues contact the owner!",
            call.message.chat.id,call.message.message_id)
        uname_str = call.from_user.username or ""
        bot.send_message(LOG_CHANNEL,
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🎬 <b>{name.upper()} WITHDRAWAL REPORT</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>User</b>\n"
            f"├ {ulink(uid,uname_str)}\n"
            f"└ <code>{uid}</code>\n\n"
            f"💳 <b>Transaction</b>\n"
            f"├ Points Deducted: {cost}\n"
            f"└ Service: {name}\n\n"
            f"🤖 Bot: @{bot.get_me().username}\n"
            f"⏱ Time: {now_str()}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━")
    else:
        c.close()
        m = bot.edit_message_text(
            f"╔══════════════════════════╗\n"
            f"║  📧 <b>MANUAL ACTIVATION</b>  ║\n"
            f"╚══════════════════════════╝\n\n"
            f"🎬 <b>Service:</b> {name}\n"
            f"💎 <b>Cost   :</b> {cost} pts\n\n"
            "✉️ Send your <b>email address</b>:\n"
            "⏳ Owner will activate it shortly.",
            call.message.chat.id,call.message.message_id)
        bot.register_next_step_handler(m, lambda msg: _manual_email(msg,name,cost))

def _manual_email(msg,svc_name,cost):
    uid=msg.from_user.id; email=msg.text.strip()
    if get_pts(uid)<cost: bot.send_message(uid,"❌ Not enough points!"); return
    deduct_pts(uid,cost)
    c=db(); c.execute("INSERT INTO pending_withdraw (uid,service,email,requested_at) VALUES (?,?,?,?)",
                      (uid,svc_name,email,datetime.datetime.now().isoformat())); c.commit(); c.close()
    bot.send_message(uid,
        f"╔══════════════════════════╗\n"
        f"║  ⏳ <b>REQUEST SUBMITTED</b>  ║\n"
        f"╚══════════════════════════╝\n\n"
        f"📧 <b>Email  :</b> <code>{email}</code>\n"
        f"🎬 <b>Service:</b> {svc_name}\n"
        f"💎 <b>Deducted:</b> {cost} pts\n\n"
        "⏳ Wait for owner to activate.\n🆘 For issues use Support.")
    uname_str=msg.from_user.username or ""
    bot.send_message(LOG_CHANNEL,
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📧 <b>MANUAL REQUEST</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 {ulink(uid,uname_str)} | <code>{uid}</code>\n"
        f"🎬 Service : {svc_name}\n"
        f"📧 Email   : <code>{email}</code>\n"
        f"💎 Points  : {cost}\n"
        f"⏱ {now_str()}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━")

# ══════════════════════════════════════════════
#  🎁 GIFT CODE  (/redeem + button)
# ══════════════════════════════════════════════
def _do_redeem(uid, raw):
    code = raw.strip().upper()
    c = db(); row = c.execute("SELECT * FROM codes WHERE code=?", (code,)).fetchone()
    if not row: c.close(); return "╔════════════════════╗\n║  ❌ <b>INVALID CODE</b>  ║\n╚════════════════════╝\n\nThis code does not exist."
    if c.execute("SELECT 1 FROM redeemed WHERE uid=? AND code=?", (uid,code)).fetchone():
        c.close(); return "⚠️ You already redeemed this code!"
    if row["uses"] >= row["max_uses"]: c.close(); return "╔═══════════════════════╗\n║  ⚡ <b>CODE EXHAUSTED</b>  ║\n╚═══════════════════════╝\n\n❌ No uses left!"
    on_cd, secs = check_cooldown(uid)
    if on_cd: return f"╔════════════════════════╗\n║  ⏳ <b>COOLDOWN ACTIVE</b>  ║\n╚════════════════════════╝\n\nTry again in <b>{fmt_time(secs)}</b>"
    pts = row["points"]
    c.execute("UPDATE codes SET uses=uses+1 WHERE code=?",(code,))
    c.execute("INSERT OR IGNORE INTO redeemed VALUES (?,?)",(uid,code))
    c.execute("UPDATE users SET points=points+? WHERE uid=?",(pts,uid))
    c.commit(); c.close(); set_cooldown(uid)
    uses_left = row["max_uses"]-row["uses"]-1
    return (f"╔════════════════════════╗\n"
            f"║  ✅ <b>REDEEM SUCCESSFUL</b> ║\n"
            f"╚════════════════════════╝\n\n"
            f"🎁 <b>Points Earned :</b> +{pts}\n"
            f"💰 <b>Total Points  :</b> {get_pts(uid)}\n"
            f"⚡ <b>Code Uses Left:</b> {uses_left}")

@bot.message_handler(commands=["redeem"])
def cmd_redeem(msg):
    uid=msg.from_user.id; ensure_user(uid,msg.from_user.username)
    if guard(uid): return
    parts=msg.text.split()
    if len(parts)<2: bot.send_message(uid,"Usage: /redeem <code>"); return
    bot.send_message(uid,_do_redeem(uid,parts[1]))

@bot.message_handler(func=lambda m: m.text=="🎁 Gift Code")
def gift_code(msg):
    uid=msg.from_user.id
    if guard(uid,msg.from_user.username): return
    if check_force_sub(uid): bot.send_message(uid,"⚠️ Join all channels first!",reply_markup=force_sub_kb()); return
    sent=bot.send_message(uid,
        "╔═══════════════════════╗\n"
        "║   🎁 <b>REDEEM CODE</b>    ║\n"
        "╚═══════════════════════╝\n\n"
        "✏️ Send your gift code:")
    bot.register_next_step_handler(sent, lambda m: bot.send_message(uid,_do_redeem(uid,m.text or "")))

# ══════════════════════════════════════════════
#  📦 STOCK STATUS
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="📦 Stock")
def stock_status(msg):
    uid=msg.from_user.id
    if guard(uid,msg.from_user.username): return
    c=db(); rows=c.execute("SELECT service,COUNT(*) cnt FROM stock WHERE taken=0 GROUP BY service").fetchall(); c.close()
    if not rows:
        bot.send_message(uid,
            "╔══════════════════════╗\n"
            "║  📦 <b>STOCK STATUS</b>  ║\n"
            "╚══════════════════════╝\n\n"
            "😔 All services are currently <b>Out of Stock</b>!"); return
    txt="╔══════════════════════╗\n║  📦 <b>STOCK STATUS</b>  ║\n╚══════════════════════╝\n\n"
    for r in rows: txt+=f"🎬 <b>{r['service']}</b>: {r['cnt']} account(s)\n"
    bot.send_message(uid,txt)

# ══════════════════════════════════════════════
#  📸 PROOFS
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="📸 Proofs")
def proofs(msg):
    uid=msg.from_user.id
    if guard(uid,msg.from_user.username): return
    kb=types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton("📸 Submit My Proof",callback_data="submit_proof"))
    try:
        info=bot.get_chat(PROOF_CHANNEL)
        if info.username: kb.add(types.InlineKeyboardButton("📢 View Proof Channel",url=f"https://t.me/{info.username}"))
    except: pass
    bot.send_message(uid,
        "╔══════════════════════╗\n"
        "║    📸 <b>PROOFS</b>     ║\n"
        "╚══════════════════════╝\n\n"
        "Got your account? Share your screenshot\n"
        "and get featured in our proof channel! 🌟",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data=="submit_proof")
def cb_submit(call):
    sent=bot.send_message(call.from_user.id,"📸 Send your <b>screenshot</b> as a photo:")
    bot.register_next_step_handler(sent,_recv_proof)

def _recv_proof(msg):
    uid=msg.from_user.id; uname_str=msg.from_user.username or str(uid)
    if not msg.photo: bot.send_message(uid,"❌ Please send a photo/screenshot!"); return
    bot.send_photo(PROOF_CHANNEL,msg.photo[-1].file_id,
        caption=f"📸 <b>NEW PROOF RECEIVED</b>\n👤 USER: {uname_str}\n🆔 ID: <code>{uid}</code>")
    bot.send_message(uid,"✅ Proof submitted! Thank you 🙌")

# ══════════════════════════════════════════════
#  🆘 SUPPORT
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: m.text=="🆘 Support")
def support(msg):
    uid=msg.from_user.id
    if guard(uid,msg.from_user.username): return
    oid=int(get_cfg("owner_id",str(OWNER_ID)))
    try:
        info=bot.get_chat(oid)
        ref=f"@{info.username}" if info.username else f'<a href="tg://user?id={oid}">Owner</a>'
    except: ref=f'<a href="tg://user?id={oid}">Owner</a>'
    bot.send_message(uid,
        "╔════════════════════╗\n"
        "║   🆘 <b>SUPPORT</b>    ║\n"
        "╚════════════════════╝\n\n"
        f"📩 <b>Contact:</b> {ref}\n\n"
        "⏰ We'll respond ASAP!")

# ══════════════════════════════════════════════
#  🔑 ADMIN PANEL
# ══════════════════════════════════════════════
@bot.message_handler(commands=["admin"])
def admin_panel(msg):
    uid=msg.from_user.id; ensure_user(uid,msg.from_user.username)
    if not is_admin(uid): bot.send_message(uid,"❌ Access denied."); return
    bot.send_message(uid,
        "╔═════════════════════╗\n"
        "║  🔑 <b>ADMIN PANEL</b>  ║\n"
        "╚═════════════════════╝\n\n"
        "Manage your bot below.",reply_markup=admin_kb())

# ── 📦 ADD STOCK ──────────────────────────────
@bot.message_handler(func=lambda m: m.text=="📦 Add Stock" and is_admin(m.from_user.id))
def add_stock(msg):
    c=db(); svcs=c.execute("SELECT name FROM services").fetchall(); c.close()
    kb=types.InlineKeyboardMarkup(row_width=1)
    for s in svcs: kb.add(types.InlineKeyboardButton(f"🎬 {s['name']}",callback_data=f"addstk:{s['name']}"))
    kb.add(types.InlineKeyboardButton("➕ Create New Service",callback_data="addstk:__NEW__"))
    bot.send_message(msg.from_user.id,
        "╔════════════════════╗\n"
        "║  📦 <b>ADD STOCK</b>  ║\n"
        "╚════════════════════╝\n\n"
        "Select service:",reply_markup=kb)

_svc_tmp={}

@bot.callback_query_handler(func=lambda c: c.data.startswith("addstk:"))
def cb_addstk(call):
    uid=call.from_user.id; name=call.data[7:]
    if name=="__NEW__":
        sent=bot.send_message(uid,"✏️ Enter <b>new service name</b>:")
        bot.register_next_step_handler(sent,_new_svc_name); return
    sent=bot.send_message(uid,
        f"📦 <b>Add stock for: {name}</b>\n\n"
        "Send accounts, one per line:\n<code>email@example.com:password</code>\n\n"
        "Or upload a <b>.txt</b> file.")
    bot.register_next_step_handler(sent, lambda m: _recv_stock(m,name))

def _new_svc_name(msg):
    uid=msg.from_user.id; _svc_tmp[uid]={"name":msg.text.strip()}
    sent=bot.send_message(uid,"📝 Enter a short <b>description</b>:")
    bot.register_next_step_handler(sent,_new_svc_desc)

def _new_svc_desc(msg):
    uid=msg.from_user.id; _svc_tmp[uid]["description"]=msg.text.strip()
    sent=bot.send_message(uid,"💎 How many <b>points</b> to cost?")
    bot.register_next_step_handler(sent,_new_svc_cost)

def _new_svc_cost(msg):
    uid=msg.from_user.id
    try: _svc_tmp[uid]["cost"]=int(msg.text.strip())
    except: bot.send_message(uid,"❌ Invalid number."); return
    kb=types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton("⚡ Instant",callback_data="svctype:instant"),
           types.InlineKeyboardButton("📧 Manual", callback_data="svctype:manual"))
    bot.send_message(uid,"🚀 <b>Delivery type?</b>",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("svctype:"))
def cb_svctype(call):
    uid=call.from_user.id; delivery=call.data[8:]; tmp=_svc_tmp.pop(uid,{})
    if not tmp: bot.answer_callback_query(call.id,"Session expired.",show_alert=True); return
    c=db(); c.execute("INSERT OR REPLACE INTO services VALUES (?,?,?,?)",
                      (tmp["name"],tmp["cost"],delivery,tmp["description"])); c.commit(); c.close()
    bot.edit_message_text(
        f"✅ <b>Service created!</b>\n\n"
        f"🎬 {tmp['name']}\n💎 {tmp['cost']} pts\n🚀 {delivery}\n📝 {tmp['description']}",
        call.message.chat.id,call.message.message_id)

def _recv_stock(msg,svc):
    uid=msg.from_user.id; lines=[]
    if msg.document and msg.document.file_name.endswith(".txt"):
        data=bot.download_file(bot.get_file(msg.document.file_id).file_path)
        lines=[l.strip() for l in data.decode("utf-8",errors="ignore").splitlines() if ":"in l]
    elif msg.text:
        lines=[l.strip() for l in msg.text.splitlines() if ":"in l]
    if not lines: bot.send_message(uid,"❌ No valid accounts. Use email:pass format."); return
    now=datetime.datetime.now().isoformat()
    c=db()
    for line in lines: c.execute("INSERT INTO stock (service,credential,added_by,added_at) VALUES (?,?,?,?)",(svc,line,uid,now))
    total=c.execute("SELECT COUNT(*) FROM stock WHERE service=? AND taken=0",(svc,)).fetchone()[0]
    c.commit(); c.close()
    uname_str=f"@{msg.from_user.username}" if msg.from_user.username else str(uid)
    bot.send_message(uid,f"✅ Added <b>{len(lines)}</b> account(s) for <b>{svc}</b>!")
    bot.send_message(LOG_CHANNEL,
        f"✨🔥 <b>{len(lines)} New Account(s) Added!</b> 🔥✨\n"
        f"👤 Added by: {uname_str}\n"
        f"🎬 Service: {svc}\n"
        f"📦 Total in stock: {total}\n"
        f"🎉 Grab them before they run out!")

# ── 🎁 CREATE CODE ────────────────────────────
@bot.message_handler(func=lambda m: m.text=="🎁 Create Code" and is_admin(m.from_user.id))
def create_code(msg):
    sent=bot.send_message(msg.from_user.id,
        "╔══════════════════════════╗\n"
        "║  🎁 <b>CREATE GIFT CODE</b>  ║\n"
        "╚══════════════════════════╝\n\n"
        "Format: <code>CODE POINTS MAX_USES</code>\n"
        "Example: <code>NETFLIX10 5 100</code>\n\n"
        "Or use <code>AUTO</code> to generate random code.")
    bot.register_next_step_handler(sent,_create_code_step)

def _create_code_step(msg):
    uid=msg.from_user.id; parts=msg.text.strip().split()
    if len(parts)!=3: bot.send_message(uid,"❌ Format: CODE POINTS MAX_USES"); return
    code,pts_s,uses_s=parts
    try: pts=int(pts_s); uses=int(uses_s)
    except: bot.send_message(uid,"❌ Points/uses must be numbers."); return
    code="".join(random.choices(string.ascii_uppercase+string.digits,k=8)) if code.upper()=="AUTO" else code.upper()
    c=db()
    if c.execute("SELECT 1 FROM codes WHERE code=?",(code,)).fetchone(): c.close(); bot.send_message(uid,"❌ Code exists!"); return
    c.execute("INSERT INTO codes VALUES (?,?,?,0,?,?)",(code,pts,uses,uid,datetime.datetime.now().isoformat()))
    c.commit(); c.close()
    bot.send_message(uid,
        f"╔═══════════════════════╗\n"
        f"║  ✅ <b>CODE CREATED!</b>  ║\n"
        f"╚═══════════════════════╝\n\n"
        f"🎁 Code     : <code>{code}</code>\n"
        f"💎 Points   : {pts}\n"
        f"⚡ Max Uses : {uses}")

# ── 🎟️ LIST CODES ─────────────────────────────
@bot.message_handler(func=lambda m: m.text=="🎟️ List Codes" and is_admin(m.from_user.id))
def list_codes(msg):
    c=db(); codes=c.execute("SELECT code,points,max_uses,uses FROM codes").fetchall(); c.close()
    if not codes: bot.send_message(msg.from_user.id,"🎁 No codes yet."); return
    txt="╔══════════════════════════╗\n║  🎟️ <b>ALL GIFT CODES</b>   ║\n╚══════════════════════════╝\n\n"
    for r in codes:
        left=r["max_uses"]-r["uses"]; e="✅" if left>0 else "❌"
        txt+=f"{e} <code>{r['code']}</code>  💎{r['points']}  ⚡{left}/{r['max_uses']}\n"
    bot.send_message(msg.from_user.id,txt)

# ── 📢 BROADCAST ──────────────────────────────
@bot.message_handler(func=lambda m: m.text=="📢 Broadcast" and is_admin(m.from_user.id))
def broadcast_prompt(msg):
    sent=bot.send_message(msg.from_user.id,"📢 <b>BROADCAST</b>\n\nSend any message (text/photo/video):")
    bot.register_next_step_handler(sent,_do_broadcast)

def _do_broadcast(msg):
    uid=msg.from_user.id; c=db()
    users=[r["uid"] for r in c.execute("SELECT uid FROM users WHERE banned=0").fetchall()]; c.close()
    ok=0; fail=0
    for t in users:
        try: bot.copy_message(t,uid,msg.message_id); ok+=1; import time; time.sleep(0.04)
        except: fail+=1
    bot.send_message(uid,f"📢 <b>Broadcast Complete!</b>\n\n✅ Sent: {ok}\n❌ Failed: {fail}")

# ── 📊 STATS ──────────────────────────────────
@bot.message_handler(func=lambda m: m.text=="📊 Statistics" and is_admin(m.from_user.id))
def stats(msg):
    c=db()
    u=c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    b=c.execute("SELECT COUNT(*) FROM users WHERE banned=1").fetchone()[0]
    a=c.execute("SELECT COUNT(*) FROM stock WHERE taken=0").fetchone()[0]
    w=c.execute("SELECT COUNT(*) FROM stock WHERE taken=1").fetchone()[0]
    cd=c.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
    p=c.execute("SELECT COUNT(*) FROM pending_withdraw WHERE status='pending'").fetchone()[0]
    c.close()
    bot.send_message(msg.from_user.id,
        f"╔══════════════════════════╗\n"
        f"║   📊 <b>BOT STATISTICS</b>   ║\n"
        f"╚══════════════════════════╝\n\n"
        f"👥 Total Users    : {u}\n"
        f"🚫 Banned Users   : {b}\n"
        f"📦 Stock Available: {a}\n"
        f"✅ Accounts Sent  : {w}\n"
        f"🎁 Gift Codes     : {cd}\n"
        f"⏳ Pending Manual : {p}")

# ── ⚙️ SETTINGS ───────────────────────────────
@bot.message_handler(func=lambda m: m.text=="⚙️ Settings" and is_admin(m.from_user.id))
def settings_menu(msg):
    cd=get_cfg("cooldown_minutes","10")
    ppr=get_cfg("points_per_referral","1")
    oid=get_cfg("owner_id",str(OWNER_ID))
    mnt=get_cfg("maintenance","0")
    kb=types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f"⏱ Cooldown: {cd} min",      callback_data="cfg:cooldown"))
    kb.add(types.InlineKeyboardButton(f"💎 Points/Referral: {ppr}", callback_data="cfg:ref_pts"))
    kb.add(types.InlineKeyboardButton(f"👑 Owner ID: {oid}",         callback_data="cfg:owner"))
    mnt_lbl=("🔴 Maintenance: ON (tap OFF)" if mnt=="1" else "🟢 Maintenance: OFF (tap ON)")
    kb.add(types.InlineKeyboardButton(mnt_lbl,callback_data="cfg:toggle_mnt"))
    bot.send_message(msg.from_user.id,
        "╔═══════════════════════╗\n"
        "║  ⚙️ <b>ADMIN SETTINGS</b>  ║\n"
        "╚═══════════════════════╝\n\n"
        "Tap a setting to change it:",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("cfg:"))
def cb_cfg(call):
    uid=call.from_user.id; key=call.data[4:]
    if key=="toggle_mnt":
        new="0" if get_cfg("maintenance")=="1" else "1"
        set_cfg("maintenance",new)
        bot.answer_callback_query(call.id,f"{'🔴 Maintenance ON' if new=='1' else '🟢 Maintenance OFF'}",show_alert=True); return
    pmap={"cooldown":("⏱ New cooldown (minutes):","cooldown_minutes","⏱ Updated!"),
          "ref_pts": ("💎 Points per referral:","points_per_referral","💎 Updated!"),
          "owner":   ("👑 New owner ID:","owner_id","👑 Updated!")}
    if key in pmap:
        prompt,k,ok=pmap[key]
        sent=bot.send_message(uid,prompt)
        bot.register_next_step_handler(sent,lambda m,kk=k,s=ok:_save_cfg(m,kk,s))

def _save_cfg(msg,key,ok):
    try: int(msg.text.strip()); set_cfg(key,msg.text.strip()); bot.send_message(msg.from_user.id,f"✅ {ok}")
    except: bot.send_message(msg.from_user.id,"❌ Must be a number.")

# ── 🛍️ SERVICES ──────────────────────────────
@bot.message_handler(func=lambda m: m.text=="🛍️ Services" and is_admin(m.from_user.id))
def services_menu(msg):
    c=db(); svcs=c.execute("SELECT name,points_cost,delivery FROM services").fetchall(); c.close()
    if not svcs: bot.send_message(msg.from_user.id,"❌ No services yet."); return
    kb=types.InlineKeyboardMarkup(row_width=1)
    for s in svcs:
        kb.add(types.InlineKeyboardButton(f"🎬 {s['name']} | 💎{s['points_cost']} | {s['delivery']} — tap to delete",
                                          callback_data=f"delsvc:{s['name']}"))
    bot.send_message(msg.from_user.id,"🛍️ <b>Services</b> (tap to delete):",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("delsvc:"))
def cb_delsvc(call):
    name=call.data[7:]
    c=db(); c.execute("DELETE FROM services WHERE name=?",(name,)); c.commit(); c.close()
    bot.answer_callback_query(call.id,f"✅ {name} deleted.",show_alert=True)
    bot.edit_message_text(f"🗑️ Service <b>{name}</b> deleted.",call.message.chat.id,call.message.message_id)

# ── ⏳ PENDING WITHDRAWALS ────────────────────
@bot.message_handler(func=lambda m: m.text=="⏳ Pending" and is_admin(m.from_user.id))
def pending(msg):
    c=db(); rows=c.execute("SELECT * FROM pending_withdraw WHERE status='pending'").fetchall(); c.close()
    if not rows: bot.send_message(msg.from_user.id,"✅ No pending withdrawals!"); return
    for r in rows:
        kb=types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton("✅ Fulfilled",callback_data=f"pok:{r['id']}"),
               types.InlineKeyboardButton("❌ Reject",   callback_data=f"pno:{r['id']}"))
        bot.send_message(msg.from_user.id,
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"⏳ <b>PENDING #{r['id']}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 UID    : <code>{r['uid']}</code>\n"
            f"🎬 Service: {r['service']}\n"
            f"📧 Email  : <code>{r['email']}</code>\n"
            f"⏱ At     : {r['requested_at'][:19]}\n"
            f"━━━━━━━━━━━━━━━━━━━━━",reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("pok:") or c.data.startswith("pno:"))
def cb_pending(call):
    action,pid=call.data[:3],int(call.data[4:])
    c=db(); row=c.execute("SELECT * FROM pending_withdraw WHERE id=?",(pid,)).fetchone()
    if not row: bot.answer_callback_query(call.id,"Not found.",show_alert=True); c.close(); return
    status="done" if action=="pok" else "rejected"
    c.execute("UPDATE pending_withdraw SET status=? WHERE id=?",(status,pid)); c.commit(); c.close()
    if action=="pok":
        bot.edit_message_text(f"✅ Pending #{pid} marked <b>fulfilled</b>.",call.message.chat.id,call.message.message_id)
        try: bot.send_message(row["uid"],
            f"✅ <b>Your withdrawal is activated!</b>\n\n"
            f"🎬 {row['service']}\n📧 Check <code>{row['email']}</code> 🎉")
        except: pass
    else:
        bot.edit_message_text(f"❌ Pending #{pid} <b>rejected</b>.",call.message.chat.id,call.message.message_id)
        try: bot.send_message(row["uid"],f"❌ <b>Withdrawal rejected.</b>\n🎬 {row['service']}\n🆘 Contact support.")
        except: pass

# ── 🚫 BAN / ✅ UNBAN ─────────────────────────
@bot.message_handler(func=lambda m: m.text=="🚫 Ban User" and is_admin(m.from_user.id))
def ban_prompt(msg):
    sent=bot.send_message(msg.from_user.id,"🚫 Enter <b>User ID</b> to ban:")
    bot.register_next_step_handler(sent,lambda m:_set_ban(m,1))

@bot.message_handler(func=lambda m: m.text=="✅ Unban User" and is_admin(m.from_user.id))
def unban_prompt(msg):
    sent=bot.send_message(msg.from_user.id,"✅ Enter <b>User ID</b> to unban:")
    bot.register_next_step_handler(sent,lambda m:_set_ban(m,0))

def _set_ban(msg,val):
    try:
        t=int(msg.text.strip())
        c=db(); c.execute("UPDATE users SET banned=? WHERE uid=?",(val,t)); c.commit(); c.close()
        action="banned" if val else "unbanned"
        bot.send_message(msg.from_user.id,f"✅ User <code>{t}</code> {action}.")
        try: bot.send_message(t,f"{'🚫 You have been <b>banned</b>.' if val else '✅ You have been <b>unbanned</b>. Welcome back!'}")
        except: pass
    except: bot.send_message(msg.from_user.id,"❌ Invalid ID.")

# ── USER MENU shortcut ────────────────────────
@bot.message_handler(func=lambda m: m.text=="🏠 User Menu" and is_admin(m.from_user.id))
def back_user(msg):
    bot.send_message(msg.from_user.id,"🏠 Switched to user menu.",reply_markup=main_kb())

# ══════════════════════════════════════════════
#  INLINE ADMIN COMMANDS
# ══════════════════════════════════════════════
@bot.message_handler(commands=["addpoints"])
def cmd_addpoints(msg):
    if not is_admin(msg.from_user.id): return
    p=msg.text.split()
    if len(p)!=3: bot.send_message(msg.from_user.id,"Usage: /addpoints UID AMOUNT"); return
    try:
        t,n=int(p[1]),int(p[2]); add_pts(t,n)
        bot.send_message(msg.from_user.id,f"✅ Added {n} pts → <code>{t}</code>.")
        try: bot.send_message(t,f"🎁 Admin credited <b>{n}</b> point(s)!")
        except: pass
    except: bot.send_message(msg.from_user.id,"❌ Invalid.")

@bot.message_handler(commands=["removepoints"])
def cmd_rmpts(msg):
    if not is_admin(msg.from_user.id): return
    p=msg.text.split()
    if len(p)!=3: bot.send_message(msg.from_user.id,"Usage: /removepoints UID AMOUNT"); return
    try: t,n=int(p[1]),int(p[2]); deduct_pts(t,n); bot.send_message(msg.from_user.id,f"✅ Removed {n} pts from <code>{t}</code>.")
    except: bot.send_message(msg.from_user.id,"❌ Invalid.")

@bot.message_handler(commands=["userinfo"])
def cmd_userinfo(msg):
    if not is_admin(msg.from_user.id): return
    p=msg.text.split()
    if len(p)!=2: bot.send_message(msg.from_user.id,"Usage: /userinfo UID"); return
    try:
        u=get_user(int(p[1]))
        if not u: bot.send_message(msg.from_user.id,"❌ Not found."); return
        bot.send_message(msg.from_user.id,
            f"👤 <b>User Info</b>\n"
            f"🆔 ID      : <code>{u['uid']}</code>\n"
            f"📛 Username: @{u['username']}\n"
            f"💎 Points  : {u['points']}\n"
            f"💵 Balance : ₹{u['balance']:.2f}\n"
            f"👥 Ref by  : {u['referred_by']}\n"
            f"🚫 Banned  : {'Yes' if u['banned'] else 'No'}\n"
            f"📅 Joined  : {str(u['joined_at'])[:10]}")
    except: bot.send_message(msg.from_user.id,"❌ Invalid ID.")

@bot.message_handler(commands=["ban"])
def cmd_ban(msg):
    if not is_admin(msg.from_user.id): return
    p=msg.text.split()
    if len(p)!=2: bot.send_message(msg.from_user.id,"Usage: /ban UID"); return
    try:
        t=int(p[1]); c=db(); c.execute("UPDATE users SET banned=1 WHERE uid=?",(t,)); c.commit(); c.close()
        bot.send_message(msg.from_user.id,f"✅ Banned <code>{t}</code>.")
    except: pass

@bot.message_handler(commands=["unban"])
def cmd_unban(msg):
    if not is_admin(msg.from_user.id): return
    p=msg.text.split()
    if len(p)!=2: bot.send_message(msg.from_user.id,"Usage: /unban UID"); return
    try:
        t=int(p[1]); c=db(); c.execute("UPDATE users SET banned=0 WHERE uid=?",(t,)); c.commit(); c.close()
        bot.send_message(msg.from_user.id,f"✅ Unbanned <code>{t}</code>.")
    except: pass

# ══════════════════════════════════════════════
#  FALLBACK
# ══════════════════════════════════════════════
@bot.message_handler(func=lambda m: True)
def fallback(msg):
    uid=msg.from_user.id; ensure_user(uid,msg.from_user.username)
    if guard(uid): return
    bot.send_message(uid,"❓ Unknown command. Use the menu below.",
                     reply_markup=admin_kb() if is_admin(uid) else main_kb())

# ══════════════════════════════════════════════
#  LAUNCH
# ══════════════════════════════════════════════
if __name__=="__main__":
    print("╔══════════════════════════════════╗")
    print("║  🎬  ZRUX STREAMING BOT  v2.0    ║")
    print("╚══════════════════════════════════╝")
    me = bot.get_me()
    print(f"  Bot : @{me.username}")
    print(f"  Owner: {OWNER_ID}")
    print("  Polling started…\n")
    bot.infinity_polling(timeout=30, long_polling_timeout=30)
