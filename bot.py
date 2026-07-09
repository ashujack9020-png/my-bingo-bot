import os
import re
import sqlite3
import datetime
from PIL import Image
import pytesseract
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, CallbackQueryHandler, filters

TOKEN = os.getenv("BOT_TOKEN")
DB_FILE = "bingo_ultimate.db"
ADMIN_ID = 8760038163 
ASSISTANT_ID = 8760038163  
ADMIN_IDS = [8760038163]
WEB_APP_URL = "https://ashujack9020-png.github.io/my-bingo-bot/" 
YOUR_TELEGRAM_USERNAME = "@ashujack9020"
LOG_GROUP_ID = -100123456789  # እዚህ ላይ ትክክለኛውን የሎግ ግሩፕ ID ያስገቡ

# Windows ላይ Tesseract-OCR የሚጠቀሙ ከሆነ ይህንን መስመር ያግብሩት፡
# pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Helper function: Get Ethiopian Local Time (UTC+3) - Python 3.12+ compatible
def get_ethiopian_time():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=3)

# Helper function: Send log messages to the LOG group
async def log_event(context: ContextTypes.DEFAULT_TYPE, message: str):
    try:
        await context.bot.send_message(chat_id=LOG_GROUP_ID, text=message, parse_mode="Markdown")
    except Exception as e:
        print(f"Logging error: {e}")

# Database Initialization
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                          (user_id INTEGER PRIMARY KEY, 
                           username TEXT, 
                           phone TEXT, 
                           balance REAL DEFAULT 10.0, 
                           games_played_today INTEGER DEFAULT 0, 
                           total_wins INTEGER DEFAULT 0, 
                           weekly_wins INTEGER DEFAULT 0, 
                           monthly_wins INTEGER DEFAULT 0,
                           referred_by INTEGER DEFAULT NULL)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS transactions 
                          (txn_id TEXT PRIMARY KEY, user_id INTEGER, amount REAL, timestamp TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS gift_claims 
                          (user_id INTEGER PRIMARY KEY, last_claim_timestamp TEXT)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS sound_settings 
                          (user_id INTEGER PRIMARY KEY, muted INTEGER DEFAULT 0)''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS withdrawals 
                          (withdraw_id INTEGER PRIMARY KEY AUTOINCREMENT, 
                           user_id INTEGER, 
                           amount REAL, 
                           bank_name TEXT, 
                           account_number TEXT, 
                           account_name TEXT, 
                           status TEXT DEFAULT 'PENDING', 
                           timestamp TEXT)''')
        conn.commit()

# Automatically resets daily games played count at midnight EAT (21:00 UTC)
async def reset_daily_stats(context: ContextTypes.DEFAULT_TYPE):
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET games_played_today = 0")
            conn.commit()
        await log_event(context, "🔄 **System Log:** ዕለታዊ የጨዋታ መረጃዎች በሙሉ በራስ-ሰር ወደ `0` ተመልሰዋል (Daily reset complete)።")
    except Exception as e:
        print(f"Reset daily stats error: {e}")

# OCR Helper: Extract reference number and amount from receipts
def extract_receipt_info(image_path):
    try:
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img, lang='eng')
        text_upper = text.upper()
        
        # Matches CBE Ref (FT...) or Telebirr ID (10-12 alphanumeric characters)
        txn_pattern = r'\b(FT\d{9,15}|[A-Z0-9]{10,12})\b'
        txn_matches = re.findall(txn_pattern, text_upper)
        
        # Matches numbers with decimal format (e.g. 100.00) or prefixed by Birr/ETB
        amounts = re.findall(r'\b\d{2,5}\.\d{2}\b', text_upper)
        if not amounts:
            amounts = re.findall(r'\b(?:BIRR|ETB|የተከፈለ)\s*[:=-]?\s*(\d{2,5})\b', text_upper)
            
        txn_id = txn_matches[0] if txn_matches else None
        
        amount = None
        if amounts:
            for val in amounts:
                try:
                    f_val = float(val)
                    if 10 <= f_val <= 10000:
                        amount = f_val
                        break
                except ValueError:
                    continue
                    
        return txn_id, amount, text
    except Exception as e:
        print(f"OCR Error: {e}")
        return None, None, ""

# Command Handler: /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if context.args and context.args[0].startswith('ref_'):
        try:
            inviter_id = int(context.args[0].split('_')[1])
            if inviter_id != user_id:
                context.user_data['inviter'] = inviter_id
        except Exception:
            pass
            
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT phone FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    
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

# Main Menu Keyboard Layout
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

# Contact Sharing Handler
async def handle_contact(update: Update, context: ContextTypes.DEFAULT_TYPE):
    contact = update.message.contact
    user_id = contact.user_id
    phone_number = contact.phone_number
    username = update.effective_user.username or f"User_{user_id}"    
    
    if contact.user_id != update.effective_user.id:
        await update.message.reply_text("❌ ስህተት! እባክዎ የእራስዎን ስልክ ቁጥር ያጋሩ።")
        return
        
    inviter_id = context.user_data.get('inviter')
    is_new_user = False
    
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        existing_user = cursor.fetchone()
        
        if not existing_user:
            is_new_user = True
            cursor.execute(
                "INSERT INTO users (user_id, username, phone, balance, referred_by) VALUES (?, ?, ?, 10.0, ?)", 
                (user_id, username, phone_number, inviter_id)
            )
        else:
            cursor.execute(
                "UPDATE users SET username = ?, phone = ? WHERE user_id = ?", 
                (username, phone_number, user_id)
            )
        conn.commit()
    
    await update.message.reply_text("✅ ምዝገባዎ ተጠናቋል!\n🎁 የ **10.00 ETB** ቦነስ ተሰጥቶዎታል።", parse_mode="Markdown")
    await log_event(context, f"👤 **አዲስ ምዝገባ:**\n• ተጠቃሚ: @{username} (`{user_id}`)\n• ስልክ: `{phone_number}`")

    if is_new_user and inviter_id:
        try:
            with sqlite3.connect(DB_FILE) as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET balance = balance + 10.0 WHERE user_id = ?", (inviter_id,))
                conn.commit()
            
            try:
                await context.bot.send_message(
                    chat_id=inviter_id, 
                    text="📢 አዲስ ሰው በሊንክዎ ተመዝግቧል!\n🎁 የ **+10.00 ETB** የግብዣ ቦነስ ተሰጥቶዎታል።"
                )
            except Exception:
                pass
                
            await log_event(context, f"🎁 **ሪፈራል ቦነስ:**\n• ጋባዥ: `{inviter_id}` የ +10.00 ETB ቦነስ አግኝቷል።\n• የተጋባዥ ID: `{user_id}`")
        except Exception as e:
            print(f"Referral processing error: {e}")
            
        context.user_data.pop('inviter', None)
        
    await show_main_menu(update, context)

# Image Receipt Processing Handler
async def handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or f"User_{user_id}"
    
    photo_file = await update.message.photo[-1].get_file()
    temp_image_path = f"temp_receipt_{user_id}.jpg"
    await photo_file.download_to_drive(temp_image_path)
    
    txn_id, amount, raw_text = extract_receipt_info(temp_image_path)
    
    detected_amount = amount if amount else 0.0
    detected_txn = txn_id if txn_id else "አልተገኘም"
    
    if txn_id:
        # Prevent callback overflow (limit txn_id size inside callback data)
        if len(detected_txn) > 15:
            detected_txn = detected_txn[:15]
            
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_id FROM transactions WHERE txn_id = ?", (txn_id,))
            already_used = cursor.fetchone()
            if already_used:
                await update.message.reply_text("🚨 **ይህ ደረሰኝ ከዚህ ቀደም ጥቅም ላይ ውሏል!** እባክዎ ትክክለኛውን ደረሰኝ ይላኩ።")
                try:
                    os.remove(temp_image_path)
                except Exception:
                    pass
                return

    await update.message.reply_text("⏳ ደረሰኝዎ ደርሶናል! በአስተዳዳሪው ተረጋግጦ ባላንስዎ እስኪሞላ ድረስ እባክዎ ጥቂት ደቂቃዎችን ይጠብቁ።")
    
    approve_data = f"apv_{user_id}_{detected_amount}_{detected_txn}"[:64]
    reject_data = f"rej_{user_id}_{detected_txn}"[:64]
    
    admin_keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ አጽድቅ (Approve)", callback_data=approve_data),
            InlineKeyboardButton("❌ ውድቅ አድርግ (Reject)", callback_data=reject_data)
        ]
    ])
    
    admin_msg = (
        f"📩 **አዲስ የክፍያ ማረጋገጫ ደረሰኝ ደርሷል!**\n\n"
        f"👤 **ላኪ ተጠቃሚ፦** @{username} (`{user_id}`)\n"
        f"💰 **የተለየው የብር መጠን፦** `{detected_amount} ETB`\n"
        f"🔑 **የተለየው የግብይት ቁጥር፦** `{detected_txn}`\n\n"
        f"⚠️ *ማስታወሻ፦ የOCR ንባብ 80-90% ብቻ ትክክለኛ ስለሚሆን ምስሉን በአይንዎ አይተው ማረጋገጥዎን አይርሱ!*"
    )
    
    with open(temp_image_path, 'rb') as photo:
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=photo,
            caption=admin_msg,
            reply_markup=admin_keyboard,
            parse_mode="Markdown"
        )
        
    try:
        os.remove(temp_image_path)
    except Exception:
        pass

# Keyboard Action and Navigation Controller
async def handle_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.effective_user.id
    
    # 1. Force Registration Safeguard (Check if user exists in DB before processing any menu actions)
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT phone, balance FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    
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

    bal = row[1]
    
    # Reset withdrawal states if user clicks any menu commands
    menu_options = ['🎮 Play', '💰 Deposit', '🏧 Withdraw', '💳 Check Balance', '🎁 4-Hour Gift', '📊 Leaderboard', '🔊 Sound Settings', '📢 Invite', '📘 How To Play', '📞 Contact Us']
    if text in menu_options:
        context.user_data.pop('withdraw_state', None)
        context.user_data.pop('withdraw_bank', None)
        context.user_data.pop('withdraw_amount', None)
        context.user_data.pop('withdraw_account', None)

    wd_state = context.user_data.get('withdraw_state')
    
    if wd_state:
        if wd_state == 'select_bank':
            await update.message.reply_text("⚠️ እባክዎ ከላይ ካሉት የባንክ አማራጮች አንዱን ይምረጡ ወይም ለመሰረዝ '❌ ሰርዝ' የሚለውን ይጫኑ።")
            return
            
        elif wd_state == 'awaiting_amount':
            try:
                amount = float(text)
                if amount < 100.0 or amount > bal:
                    await update.message.reply_text(
                        f"❌ **ስህተት!** ያስገቡት መጠን ከተፈቀደው ውጭ ነው።\n"
                        f"• ዝቅተኛው ማውጫ፦ `100 ETB`\n"
                        f"• የእርስዎ ከፍተኛ ማውጫ፦ `{bal:.2f} ETB`\n"
                        f"እባክዎ ትክክለኛ መጠን በቁጥር ብቻ ያስገቡ👇"
                    )
                    return
                
                context.user_data['withdraw_amount'] = amount
                context.user_data['withdraw_state'] = 'awaiting_account'
                await update.message.reply_text("✅ እሺ! በመቀጠል ገንዘቡ የሚገባበትን **የባንክ አካውንት ቁጥር (Account Number)** ያስገቡ👇")
                return
            except ValueError:
                await update.message.reply_text("⚠️ እባክዎ መጠን በቁጥር ብቻ ያስገቡ (ምሳሌ፦ 150)👇")
                return
                
        elif wd_state == 'awaiting_account':
            context.user_data['withdraw_account'] = text
            context.user_data['withdraw_state'] = 'awaiting_name'
            await update.message.reply_text("✅ እሺ! በመጨረሻም የባንክ አካውንቱ ባለቤት **ሙሉ ስም (Account Holder Name)** ያስገቡ👇")
            return
            
        elif wd_state == 'awaiting_name':
            context.user_data['withdraw_name'] = text
            context.user_data['withdraw_state'] = None
            
            bank = context.user_data.get('withdraw_bank')
            amount = context.user_data.get('withdraw_amount')
            account = context.user_data.get('withdraw_account')
            name = text
            
            confirm_keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ ሁሉንም አረጋግጣለሁ", callback_data="wd_confirm_request"),
                 InlineKeyboardButton("❌ ሰርዝ", callback_data="wd_cancel_flow")]
            ])
            
            confirm_msg = (
                "📝 **እባክዎ መረጃዎን በድጋሚ ያረጋግጡ፦**\n\n"
                f"🏦 **ባንክ፦** `{bank}`\n"
                f"💰 **የብር መጠን፦** `{amount:.2f} ETB`\n"
                f"💳 **አካውንት ቁጥር፦** `{account}`\n"
                f"👤 **የባለቤት ስም፦** `{name}`\n\n"
                "ያስተላለፉት መረጃ ትክክል ከሆነ '✅ ሁሉንም አረጋግጣለሁ' የሚለውን ይጫኑ።"
            )
            await update.message.reply_text(confirm_msg, reply_markup=confirm_keyboard, parse_mode="Markdown")
            return

    # Menu Router logic
    if text == '🎮 Play':
        inline_keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(text="🎮 Play Now", web_app=WebAppInfo(url=f"{WEB_APP_URL}?user_id={user_id}"))]])
        await update.message.reply_text("ጨዋታውን ለመክፈት ታች ያለውን ቁልፍ ይጫኑ፦", reply_markup=inline_keyboard)
        
    elif text == '💳 Check Balance':
        await update.message.reply_text(f"💳 የእርስዎ ቀሪ ሂሳብ፦ *{bal:.2f} ETB*", parse_mode="Markdown")
        
    elif text == '🎁 4-Hour Gift':
        eat_time = get_ethiopian_time()
        current_hour = eat_time.hour
        
        if current_hour < 4:
            await update.message.reply_text("🕒 የስጦታ ሰዓት ገና አልደረሰም። ስጦታው የሚጀምረው **ከጠዋቱ 4:00 ሰዓት (Ethiopian Time)** ጀምሮ ነው።")
            return
            
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT last_claim_timestamp FROM gift_claims WHERE user_id = ?", (user_id,))
            row_claim = cursor.fetchone()
            
            can_claim = True
            if row_claim:
                last_claim = datetime.datetime.fromisoformat(row_claim[0])
                time_passed = eat_time - last_claim
                if time_passed < datetime.timedelta(hours=4):
                    can_claim = False
                    remaining = datetime.timedelta(hours=4) - time_passed
                    minutes_left = int(remaining.total_seconds() // 60)
                    await update.message.reply_text(f"❌ **ይቅርታ!** የ 4 ሰዓት ልዩ ስጦታዎን ቀድመው ወስደዋል። በድጋሚ ለመውሰድ `{minutes_left}` ደቂቃ ይቀረዎታል።")
                    return
            
            if can_claim:
                cursor.execute("UPDATE users SET balance = balance + 10.0 WHERE user_id = ?", (user_id,))
                cursor.execute("INSERT OR REPLACE INTO gift_claims (user_id, last_claim_timestamp) VALUES (?, ?)", 
                               (user_id, eat_time.isoformat()))
                conn.commit()
                await update.message.reply_text("🎉 **እንኳን ደስ አለዎት!** 🎉\n🎁 የ 4 ሰዓት ቦነስዎ ተለቋል!\n💰 **+10.00 ETB** በነፃ ወደ ሂሳብዎ ተጨምሯል።")
                await log_event(context, f"🎁 **ዕለታዊ ስጦታ:** ተጠቃሚ `{user_id}` የ 10.00 ETB ስጦታ ወስዷል።")
        
    elif text == '🔊 Sound Settings':
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT muted FROM sound_settings WHERE user_id = ?", (user_id,))
            row_sound = cursor.fetchone()
            status = row_sound[0] if row_sound else 0
        
        current_status = "🔕 ድምፅ አልባ (Muted)" if status == 1 else "🔊 በድምፅ (Unmuted)"
        inline_sound = InlineKeyboardMarkup([
            [InlineKeyboardButton(text="🔊 በድምፅ አድርግ", callback_data="sound_on"),
             InlineKeyboardButton(text="🔕 ድምፅ አልባ አድርግ", callback_data="sound_off")]
        ])
        await update.message.reply_text(f"🎧 **የቁጥር ጥሪ የድምፅ ማስተካከያ**\n\nየአሁኑ ምርጫዎ፦ *{current_status}*\nቁጥር ሲጠራ ድምፅ እንዳይረብሽዎት መምረጥ ይችላሉ👇", reply_markup=inline_sound, parse_mode="Markdown")
        
    elif text == '📊 Leaderboard':
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT username, total_wins FROM users ORDER BY total_wins DESC LIMIT 5")
            rows = cursor.fetchall()
        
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
            "ℹ️ ብር አስገብተው ሲጨርሱ **Screenshot** እና የእር
