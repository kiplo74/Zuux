# 🎬 ZRUX STREAMING BOT v2.0

A full-featured Telegram streaming account distribution bot.

---

## ⚙️ Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure `bot.py`
Open `bot.py` and fill in the **CONFIG** block at the top:

| Variable | Description |
|---|---|
| `BOT_TOKEN` | Your bot token from @BotFather |
| `OWNER_ID` | Your numeric Telegram user ID |
| `LOG_CHANNEL` | Channel ID for logs/reports (bot must be admin) |
| `PROOF_CHANNEL` | Channel ID for user proofs (bot must be admin) |
| `FORCE_SUB_CHANNELS` | List of channel usernames users must join |

### 3. Run
```bash
python bot.py
```

---

## 🌟 Features

### 👤 User Features
| Feature | Description |
|---|---|
| 🔐 Force Subscribe | Users must join all channels before using the bot |
| 💰 Balance | View points, balance, referral count |
| 👥 Refer & Earn | Unique referral link, earn points per referral |
| 🛒 Withdraw | Choose service, confirm, get account instantly or via email |
| 🎁 Gift Code | Redeem codes via button or `/redeem CODE` |
| 📦 Stock | View how many accounts are available per service |
| 📸 Proofs | Submit screenshot proofs, view proof channel |
| 🆘 Support | Contact owner directly |
| ⏳ Cooldown | After earning points, user must wait N minutes before earning again |

### 🔑 Admin Features
| Feature | Command/Button |
|---|---|
| Open admin panel | `/admin` |
| Add stock (paste or .txt file) | 📦 Add Stock |
| Create new service (instant/manual) | Via add stock → new service |
| Manage/delete services | 🛍️ Services |
| Create gift codes (or AUTO-generate) | 🎁 Create Code |
| List all codes + usage | 🎟️ List Codes |
| Broadcast to all users | 📢 Broadcast |
| View stats | 📊 Statistics |
| Change settings (cooldown, ref pts, owner, maintenance) | ⚙️ Settings |
| View & approve/reject pending withdrawals | ⏳ Pending |
| Ban / Unban users | 🚫 Ban User / ✅ Unban User |
| Add points to user | `/addpoints UID AMOUNT` |
| Remove points from user | `/removepoints UID AMOUNT` |
| View user info | `/userinfo UID` |
| Quick ban/unban | `/ban UID` / `/unban UID` |

### 📋 Withdrawal Flow
- **Instant delivery**: Account sent directly in chat from stock
- **Manual delivery**: User submits email → admin sees in ⏳ Pending → marks fulfilled → user notified

### 📢 Logs & Reports
Every withdrawal, stock addition, and manual request is posted to `LOG_CHANNEL` with full details.

---

## 🗄️ Database
SQLite (`zrux.db`) — auto-created on first run. Tables:
- `users` — all user data
- `stock` — accounts inventory
- `services` — available services
- `codes` — gift codes
- `redeemed` — code usage tracking
- `cooldowns` — per-user cooldown timestamps
- `pending_withdraw` — manual withdrawal queue
- `referrals` — referral counts
- `settings` — runtime config

---

## 📝 Notes
- Bot must be **admin** in LOG_CHANNEL and PROOF_CHANNEL
- Bot must be **admin** in all FORCE_SUB_CHANNELS
- `/start` handles referral links: `t.me/BOT?start=USER_ID`
