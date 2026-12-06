import os
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
import yt_dlp

TOKEN = os.getenv("BOT_TOKEN")
URLS = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 أهلاً بك في Video Downloader!\n"
        "أرسل رابط فيديو للبدء."
    )

async def get_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()

    if not url.startswith(("http://", "https://")):
        await update.message.reply_text("أرسل رابطاً صحيحاً.")
        return

    msg = await update.message.reply_text("🔎 جاري فحص الفيديو...")

    try:
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True}) as ydl:
            info = await asyncio.to_thread(ydl.extract_info, url, download=False)

        formats = info.get("formats", [])
        qualities = sorted({
            f"{f.get('height')}p"
            for f in formats
            if f.get("height") and f.get("vcodec") != "none"
        }, key=lambda x: int(x[:-1]))

        if not qualities:
            await msg.edit_text("لم أجد جودات متاحة لهذا الرابط.")
            return

        URLS[update.effective_user.id] = url

        keyboard = [
            [InlineKeyboardButton(q, callback_data=f"q_{q[:-1]}")]
            for q in qualities if int(q[:-1]) <= 1080
        ]

        await msg.edit_text(
            f"🎬 {info.get('title', 'Video')}\nاختر الجودة:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception:
        await msg.edit_text("تعذر فحص الرابط. قد يكون غير مدعوم.")

async def choose_quality(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "تم اختيار الجودة. مرحلة التنزيل ستُضاف في الإصدار التالي."
    )

async def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, get_video))
    app.add_handler(CallbackQueryHandler(choose_quality))
    await app.initialize()
    await app.start()
    await app.updater.start_polling()
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
