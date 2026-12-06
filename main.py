import os
import asyncio
import tempfile
import glob
import logging

import yt_dlp

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

TOKEN = os.environ["BOT_TOKEN"]
BASE_URL = os.environ["RENDER_EXTERNAL_URL"]

logging.basicConfig(level=logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 أهلاً بك في Video Downloader!\n\n"
        "أرسل رابط فيديو للبدء."
    )


async def get_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()

    if not url.startswith(("https://", "http://")):
        await update.message.reply_text("أرسل رابطاً صحيحاً.")
        return

    msg = await update.message.reply_text("🔍 أفحص الفيديو...")

    try:
        def extract():
            opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(url, download=False)

        info = await asyncio.to_thread(extract)

        formats = info.get("formats", [])
        available = {}

        for f in formats:
            height = f.get("height")
            if not height:
                continue

            if f.get("vcodec") == "none":
                continue

            if f.get("acodec") == "none":
                continue

            if height > 2160:
                continue

            quality = f"{height}p"

            if quality not in available:
                available[quality] = f["format_id"]

        if not available:
            await msg.edit_text(
                "لم أجد جودة مناسبة لهذا الفيديو."
            )
            return

        qualities = sorted(
            available.keys(),
            key=lambda x: int(x[:-1]),
            reverse=True
        )

        context.user_data["url"] = url
        context.user_data["formats"] = available

        keyboard = [
            [InlineKeyboardButton(
                quality,
                callback_data=f"download:{quality}"
            )]
            for quality in qualities
        ]

        await msg.edit_text(
            f"🎬 {info.get('title', 'Video')}\n\n"
            "اختر الجودة المطلوبة:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception:
        await msg.edit_text(
            "تعذر فحص الفيديو. تأكد من الرابط."
        )


async def download_video(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    quality = query.data.split(":")[1]

    url = context.user_data.get("url")
    formats = context.user_data.get("formats", {})

    if not url or quality not in formats:
        await query.message.reply_text(
            "انتهت صلاحية الطلب. أرسل الرابط مجدداً."
        )
        return

    format_id = formats[quality]

    await query.edit_message_text(
        f"⏳ جاري تنزيل الفيديو بجودة {quality}..."
    )

    try:
        with tempfile.TemporaryDirectory() as folder:

            def download():
                opts = {
                    "format": format_id,
                    "outtmpl": folder + "/video.%(ext)s",
                    "quiet": True,
                    "noplaylist": True,
                    "no_warnings": True
                }

                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])

            await asyncio.to_thread(download)

            files = glob.glob(folder + "/video.*")

            if not files:
                raise Exception("No video file")

            path = files[0]

            if os.path.getsize(path) > 48 * 1024 * 1024:
                await query.message.reply_text(
                    "حجم الفيديو أكبر من الحد المسموح به للإرسال."
                )
                return

            await query.message.reply_video(
                video=open(path, "rb"),
                caption=f"✅ تم التنزيل بجودة {quality}"
            )

    except Exception:
        await query.message.reply_text(
            "حدث خطأ أثناء التنزيل. جرب جودة أخرى أو رابطاً آخر."
        )


def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            get_video
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            download_video,
            pattern=r"^download:"
        )
    )

    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.environ.get("PORT", 10000)),
        url_path=TOKEN,
        webhook_url=f"{BASE_URL}/{TOKEN}"
    )


if __name__ == "__main__":
    main()
