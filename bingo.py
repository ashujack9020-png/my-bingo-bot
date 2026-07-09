import os
import sqlite3
import datetime
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, CallbackQueryHandler, filters

TOKEN = os.getenv("BOT_TOKEN")
DB_FILE = "bingo_ultimate.db"
ADMIN_ID = 8760038163 
ASSISTANT_ID = 8760038163  
ADMIN_IDS = [8760038163]
WEB_APP_URL = "https://ashujack9020-png.github.io/my-bingo-bot/" 
YOUR_TELEGRAM_USERNAME = "@ashujack9020"
LOG_GROUP_ID = -100123456789

def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                      (user_id INTEGER PRIMARY KEY, username TEXT, phone TEXT, balance REAL DEFAULT 10.0, 
                       games_played_today INTEGER DEFAULT 0, total_wins INTEGER DEFAULT 0, 
                       weekly_wins INTEGER DEFAULT 0, monthly_wins INTEGER DEFAULT 0)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS transactions (txn_id TEXT PRIMARY KEY, user_id INTEGER, amount REAL)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS gift_claims (user_id INTEGER, claim_date TEXT, claim_hour INTEGER)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS sound_settings (user_id INTEGER PRIMARY KEY, muted INTEGER DEFAULT 0)''')
    conn.commit()
    conn.close()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if context.args and context.args[0].startswith('ref_'):
        try:
            context.user_data['inviter'] = context.args[0].split('_')[1]
        except Exception:
            pass
            
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT phone FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        phone_keyboard = [[KeyboardButton(text="📱 ስልክ ቁጥርዎን ያጋሩ (Share Contact)", request_contact=True)]]
        reply_markup = ReplyKeyboardMarkup(phone_keyboard, resize_keyboard=True, one_time_keyboard=True)
        guard_text = (
            "⚠️ **ደህንነትን ለማረጋገጥ እና ማጭበርበርን ለመከላከል፦**\n"
            "እባክዎ መጀመሪያ ታች ያለውን **'📱 ስልክ ቁጥርዎን ያጋሩ'** የሚለውን ቁልፍ ተጭነው ይመዝገቡ።\n\n"
            "🎁 እንደገቡ የ **10.00 ETB** መመዝገቢያ ቦነስ በነፃ ያገኛሉ!"
        )
        await update.message.reply_text(guard_text, reply_markup=reply_markup, parse_mode="Markdown")
        return
        
    await show_main_menu(update, context)

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        ['🎮 Play'],
        ['💰 Deposit', '🏧 Withdraw'],
        ['💳 Check Balance', '🎁 4-Hour Gift'],
        ['📊 Leaderboard', '🔊 Sound Settings'],
        ['📢 Invite', '📘 How To Play'],
        ['📞 Contact Us']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text("🏆 ዋና ማውጫ። የፈለጉትን ምርጫ ይጫኑ👇", reply_markup=reply_markup)

async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    user_id = contact.user_id
    phone_number = contact.phone_number
    username = update.effective_user.username or f"User_{user_id}"    
    
    if contact.user_id != update.effective_user.id:
        await update.message.reply_text("❌ ስህተት! እባክዎ የእራስዎን ስልክ ቁጥር ያጋሩ።")
        return
        
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO users (user_id, username, phone, balance) VALUES (?, ?, ?, 10.0)", 
                   (user_id, username, phone_number, 10.0))
    conn.commit()
    
    await update.message.reply_text("✅ ምዝገባዎ ተጠናቋል!\n🎁 የ **10.00 ETB** ቦነስ ተሰጥቶዎታል።", parse_mode="Markdown")
    
    inviter_id_str = context.user_data.get('inviter')
    if inviter_id_str:
        try:
            inviter_id = int(inviter_id_str)
            if inviter_id != user_id:
                cursor.execute("UPDATE users SET balance = balance + 10.0 WHERE user_id = ?", (inviter_id,))
                conn.commit()
                try:
                    await context.bot.send_message(chat_id=inviter_id, text="📢 አዲስ ሰው በሊንክዎ ተመዝግቧል!\n🎁 የ **+10.00 ETB** የግብዣ ቦነስ ተሰጥቶዎታል።")
                except Exception: 
                    pass
        except Exception: 
            pass
        context.user_data.pop('inviter', None)
        
    conn.close()
    await show_main_menu(update, context)

async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    bal = row[0] if row else 10.0
    conn.close()
    
    if text == '🎮 Play':
        inline_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(text="🎮 Play Now", web_app=WebAppInfo(url=f"{WEB_APP_URL}?user_id={user_id}"))]])
        await update.message.reply_text("ጨዋታውን ለመክፈት ታች ያለውን ቁልፍ ይጫኑ፦", reply_markup=inline_keyboard)
        
    elif text == '💳 Check Balance':
        await update.message.reply_text(f"💳 የእርስዎ ቀሪ ሂሳብ፦ *{bal:.2f} ETB*", parse_mode="Markdown")
        
    elif text == '🎁 4-Hour Gift':
        now = datetime.datetime.now()
        today = datetime.date.today().isoformat()
        current_hour = now.hour
        if current_hour < 4:
            await update.message.reply_text("🕒 የስጦታ ሰዓት ገና አልደረሰም። ስጦታው የሚጀምረው **ከጠዋቱ 4:00 ሰዓት** ጀምሮ ነው።")
            return
            
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM gift_claims WHERE user_id = ? AND claim_date = ?", (user_id, today))
        already_claimed = cursor.fetchone()
        if already_claimed:
            await update.message.reply_text("❌ **ይቅርታ!** የዛሬውን የ 4 ሰዓት ልዩ ስጦታዎን ቀድመው ወስደዋል። ነገ በድጋሚ ይሞክሩ።")
        else:
            cursor.execute("UPDATE users SET balance = balance + 10.0 WHERE user_id = ?", (user_id,))
            cursor.execute("INSERT INTO gift_claims VALUES (?, ?, ?)", (user_id, today, current_hour))
            conn.commit()
            await update.message.reply_text("🎉 **እንኳን ደስ አለዎት!** 🎉\n🎁 የ 4 ሰዓት ቦነስዎ ተለቋል!\n💰 **+10.00 ETB** በነፃ ወደ ሂሳብዎ ተጨምሯል።")
        conn.close()
        
    elif text == '🔊 Sound Settings':
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT muted FROM sound_settings WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        status = row[0] if row else 0
        conn.close()
        
        current_status = "🔕 ድምፅ አልባ (Muted)" if status == 1 else "🔊 በድምፅ (Unmuted)"
        inline_sound = InlineKeyboardMarkup([
            [InlineKeyboardButton(text="🔊 በድምፅ አድርግ", callback_data="sound_on"),
             InlineKeyboardButton(text="🔕 ድምፅ አልባ አድርግ", callback_data="sound_off")]
        ])
        await update.message.reply_text(f"🎧 **የቁጥር ጥሪ የድምፅ ማስተካከያ**\n\nየአሁኑ ምርጫዎ፦ *{current_status}*\nቁጥር ሲጠራ ድምፅ እንዳይረብሽዎት መምረጥ ይችላሉ👇", reply_markup=inline_sound, parse_mode="Markdown")
        
    elif text == '📊 Leaderboard':
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT username, total_wins FROM users ORDER BY total_wins DESC LIMIT 5")
        rows = cursor.fetchall()
        conn.close()
        
        board_text = "📊 🏆 **የቢንጎ ከፍተኛ አሸናፊዎች ሰሌዳ (Leaderboard)** 🏆 📊\n\n"
        board_text += "🥇 **በቀን / በጠቅላላ ብዙ የበሉ፦**\n"
        for i, r in enumerate(rows):
            board_text += f"{i+1}. @{r[0]} — `{r[1]} ጊዜ` 🏆\n"
        await update.message.reply_text(board_text, parse_mode="Markdown")
        
    elif text == '📢 Invite':
        bot_username = context.bot.username
        ref_link = f"https://t.me/{bot_username}?start=ref_{user_id}"
        invite_text = (
            "📢 **ሰዎችን ይጋብዙ - ብር ያግኙ!** 📢\n\n"
            "የእርስዎን መጋበዣ ሊንክ ለጓደኞችዎ በማጋራት አዲስ ሰዎችን ይጋብዙ።\n"
            "🎯 እያንዳንዱ ሊንክዎን ተጭኖ የሚመዘገብ **አዲስ ሰው +10.00 ETB** በነፃ ወደ ሂሳብዎ ያስገኝልዎታል!\n\n"
            f"🔗 የእርስዎ መጋበዣ ሊንክ👇\n`{ref_link}`"
        )
        await update.message.reply_text(invite_text, parse_mode="Markdown")
        
    elif text == '💰 Deposit':
        deposit_text = (
            "💰 **የቢንጎ መጫወቻ ብር ማስገቢያ መመሪያ** 💰\n\n"
            "የካርድ መግዣ ብር በሚከተሉት የባንክ አካውንቶች ያስገቡ👇\n\n"
            "📱 **በቴሌብር (Telebirr)፦**\n• ቁጥር፦ `0991515755` — ስም፦ አሸናፊ (Ashenafi)\n\n"
            "🏦 **በንግድ ባንክ (CBE)፦**\n• አካውንት፦ `1000528063512` — ስም፦ አሸናፊ (Ashenafi)\n\n"
            "ℹ️ ብር አስገብተው ሲጨርሱ **Screenshot** እና የእርስዎን **ID** ለባለቤቱ ይልኩ👇\n"
            f"📌 የእርስዎ ቦት መለያ ቁጥር (ID)፦ `{user_id}`\n"
            f"👉 ባለቤቱን ለማናገር፦ {YOUR_TELEGRAM_USERNAME}"
        )
        await update.message.reply_text(deposit_text, parse_mode="Markdown")
        
    elif text == '🏧 Withdraw':
        withdraw_text = (
            "🏧 **ያሸነፉትን ብር ማውጫ ገጽ** 🏧\n\n"
            f"💳 **የእርስዎ ቀሪ ሂሳብ፦** `{bal:.2f} ETB`\n"
            "📝 ብር ለመቀበል የርስዎ ID፣ የብር መጠን እና የባንክ ቁጥርዎን ለባለቤቱ ይልኩ👇\n"
            f"📩 {YOUR_TELEGRAM_USERNAME}"
        )
        await update.message.reply_text(withdraw_text, parse_mode="Markdown")
        
    elif text == '📘 How To Play':
        how_to_text = (
            "📘 **የቢንጎ አጫዋች መመሪያ** 📘\n\n"
            "1. '🎮 Play' የሚለውን ቁልፍ ተጭነው ጨዋታውን ይጀምሩ።\n"
            "2. ጨዋታው ሲጀመር ካርዶችዎን ይግዙ።\n"
            "3. በጨዋታው ላይ ቁጥሮች በድምፅ እና በፅሁፍ ይጠራሉ።\n"
            "4. የተጠሩትን ቁጥሮች በካርድዎ ላይ በመንካት ይሰርዙ።\n"
            "5. ሙሉ መስመር የሰረዘ የመጀመሪያው ሰው 'BINGO' በማለት ያሸንፋል!"
        )
        await update.message.reply_text(how_to_text, parse_mode="Markdown")
        
    elif text == '📞 Contact Us':
        contact_text = (
            "📞 **እኛን ለማግኘት** 📞\n\n"
            f"ማንኛውንም ጥያቄ ወይም አስተያየት ካለዎት ባለቤቱን ማነጋገር ይችላሉ👇\n"
            f"👉 {YOUR_TELEGRAM_USERNAME}"
        )
        await update.message.reply_text(contact_text, parse_mode="Markdown")

async def handle_sound_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data
    
    muted = 1 if data == "sound_off" else 0
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO sound_settings (user_id, muted) VALUES (?, ?)", (user_id, muted))
    conn.commit()
    conn.close()
    
    status_text = "🔕 ድምፅ አልባ (Muted)" if muted == 1 else "🔊 በድምፅ (Unmuted)"
    await query.edit_message_text(text=f"✅ የድምፅ ማስተካከያዎ ተቀይሯል! የአሁኑ ምርጫዎ፦ *{status_text}*", parse_mode="Markdown")

async def add_balance_secure(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: 
        return
    try:
        target_user_id = int(context.args[0])
        amount = float(context.args[1])
        txn_id = str(context.args[2]).upper()
        
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM transactions WHERE txn_id = ?", (txn_id,))
        if cursor.fetchone():
            await update.message.reply_text(f"🚨 **የተደገመ ደረሰኝ!** የግብይት ቁጥር `{txn_id}` ቀደም ሲል ጥቅም ላይ ውሏል።")
            conn.close()
            return
            
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, target_user_id))
        cursor.execute("INSERT INTO transactions (txn_id, user_id, amount) VALUES (?, ?, ?)", (txn_id, target_user_id, amount))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(f"✅ ለተጠቃሚ {target_user_id} በተሳካ ሁኔታ {amount} ብር ተሞልቷል")
        try: 
            await context.bot.send_message(chat_id=target_user_id, text=f"🎉 የባንክ ክፍያዎ ተረጋግጧል! {amount:.2f} ETB ወደ ሂሳብዎ ተጨምሯል")
        except Exception: 
            pass
    except Exception:
        await update.message.reply_text("⚠️ አጠቃቀም፦ /addbalance [የተጫዋች_ID] [የብር_መጠን] [የግብይት_ቁጥር]")

async def sub_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: 
        return
    try:
        target_user_id = int(context.args[0])
        amount = float(context.args[1])
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, target_user_id))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"📉 ከተጠቃሚ {target_user_id} ላይ {amount} ብር ተቀንሷል")
    except Exception: 
        await update.message.reply_text("⚠️ አጠቃቀም፦ /subbalance [የተጫዋች_ID] [የብር_መጠን]")

async def game_finished(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS: 
        return
    try:
        target_user_id = int(context.args[0])
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET games_played_today = games_played_today + 1 WHERE user_id = ?", (target_user_id,))
        cursor.execute("SELECT games_played_today FROM users WHERE user_id = ?", (target_user_id,))
        row = cursor.fetchone()
        played = row[0] if row else 0
        
        bonus_msg = ""
        if played == 30:
            cursor.execute("UPDATE users SET balance = balance + 50.0 WHERE user_id = ?", (target_user_id,))
            bonus_msg = "🎁 በቀን 30 ጨዋታ ስለተጫወቱ የ +50.00 ETB ልዩ ታታሪነት ቦነስ ተሰጥቶዎታል!"
        elif played == 50:
            cursor.execute("UPDATE users SET balance = balance + 80.0 WHERE user_id = ?", (target_user_id,))
            bonus_msg = "🎁 በቀን 50 ጨዋታ ስለተጫወቱ የ +80.00 ETB ከፍተኛ ታታሪነት ቦነስ ተሰጥቶዎታል!"
        conn.commit()
        conn.close()
        
        if bonus_msg:
            try: 
                await context.bot.send_message(chat_id=target_user_id, text=bonus_msg)
            except Exception: 
                pass
        await update.message.reply_text(f"✅ የተጫዋች {target_user_id} የዛሬ የጨዋታ ብዛት፦ {played}")
    except Exception:
        await update.message.reply_text("⚠️ አጠቃቀም፦ /trackgame [የተጫዋች_ID]")

async def award_weekly_top10(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: 
        return
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users ORDER BY games_played_today DESC LIMIT 10")
    top_10 = cursor.fetchall()
    for row in top_10:
        u_id = row[0]
        cursor.execute("UPDATE users SET balance = balance + 100.0 WHERE user_id = ?", (u_id,))
        try: 
            await context.bot.send_message(chat_id=u_id, text="🎉 የ +100.00 ETB የሳምንቱ ምርጥ ተጫዋች ሽልማት ተሰጥቶዎታል።")
        except Exception: 
            pass
    conn.commit()
    conn.close()
    await update.message.reply_text("🏆 ለሳምንቱ ምርጥ 10 ተጫዋቾች ለእያንዳንዳቸው 100 ብር ታድሏል!")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addbalance", add_balance_secure))
    app.add_handler(CommandHandler("subbalance", sub_balance))
    app.add_handler(CommandHandler("trackgame", game_finished))
    app.add_handler(CommandHandler("weekly100", award_weekly_top10))
    app.add_handler(MessageHandler(filters.CONTACT, handle_contact))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_buttons))
    app.add_handler(CallbackQueryHandler(handle_sound_callback))
    app.run_polling()

if __name__ == '__main__':
    main()
