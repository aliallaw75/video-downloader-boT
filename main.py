import os
import re
import asyncio
import tempfile
import glob
import logging

import yt_dlp
import imageio_ffmpeg

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

TOKEN = os.environ["BOT_TOKEN"]
BASE_URL = os.environ["RENDER_EXTERNAL_URL"]

logging.basicConfig(level=logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("bot")

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MAX_SIZE = 48 * 1024 * 1024
MAX_HEIGHT = 1080


def short_error(e):
    text = str(e)
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    text = text.replace("ERROR: ", "").strip()
    return text[:200]


def format_for(quality):
    if quality == "best":
        return "bv*+ba/b"
    h = int(quality)
    return (
        f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]"
        f"/bv*[height<={h}]+ba"
        f"/b[height<={h}]"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 أهلاً بك في Video Downloader!\n\n"
        "أرسل رابط فيديو للبدء.\n"
        "استخدمه فقط للمحتوى الذي يحق لك تنزيله."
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
                "noplaylist": True,
                "ffmpeg_location": FFMPEG,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(url, download=False)

        info = await asyncio.to_thread(extract)

        heights = set()
        for f in info.get("formats", []):
            h = f.get("height")
            if not h:
                continue
            if f.get("vcodec") == "none":
                continue
            if h > MAX_HEIGHT:
                continue
            heights.add(h)

        qualities = [str(h) for h in sorted(heights, reverse=True)]
        if not qualities:
            qualities = ["best"]

        context.user_data["url"] = url
        context.user_data["qualities"] = qualities

        keyboard = [
            [InlineKeyboardButton(
                "أفضل جودة متاحة" if q == "best" else f"{q}p",
                callback_data=f"download:{q}",
            )]
            for q in qualities
        ]

        await msg.edit_text(
            f"🎬 {info.get('title', 'Video')}\n\nاختر الجودة المطلوبة:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    except Exception as e:
        logger.warning("extract failed: %s", short_error(e))
        await msg.edit_text(
            "تعذر فحص الفيديو.\n\nالسبب:\n" + short_error(e)
        )


async def download_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    quality = query.data.split(":")[1]
    url = context.user_data.get("url")
    qualities = context.user_data.get("qualities", [])

    if not url or quality not in qualities:
        await query.message.reply_text(
            "انتهت صلاحية الطلب. أرسل الرابط مجدداً."
        )
        return

    label = "أفضل جودة" if quality == "best" else f"{quality}p"
    await query.edit_message_text(f"⏳ جاري تنزيل الفيديو بجودة {label}...")

    try:
        with tempfile.TemporaryDirectory() as folder:

            def download():
                opts = {
                    "format": format_for(quality),
                    "outtmpl": folder + "/video.%(ext)s",
                    "merge_output_format": "mp4",
                    "ffmpeg_location": FFMPEG,
                    "quiet": True,
                    "noplaylist": True,
                    "no_warnings": True,
                    "max_filesize": MAX_SIZE,
                }
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])

            await asyncio.to_thread(download)

            files = glob.glob(folder + "/video.*")
            if not files:
                await query.message.reply_text(
                    "لم يتم تنزيل الفيديو. غالباً حجمه أكبر من الحد المسموح (48MB). جرب جودة أقل."
                )
                return

            path = files[0]

            if os.path.getsize(path) > MAX_SIZE:
                await query.message.reply_text(
                    "حجم الفيديو أكبر من الحد المسموح به للإرسال. جرب جودة أقل."
                )
                return

            with open(path, "rb") as video_file:
                await query.message.reply_video(
                    video=video_file,
                    caption=f"✅ تم التنزيل بجودة {label}",
                    supports_streaming=True,
                    read_timeout=120,
                    write_timeout=120,
                    connect_timeout=30,
                )

    except Exception as e:
        logger.warning("download failed: %s", short_error(e))
        await query.message.reply_text(
            "حدث خطأ أثناء التنزيل.\n\nالسبب:\n" + short_error(e)
        )


def main():
    app = (
        Application.builder()
        .token(TOKEN)
        .concurrent_updates(True)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, get_video)
    )
    app.add_handler(
        CallbackQueryHandler(download_video, pattern=r"^download:")
    )

    app.run_webhook(
        listen="0.0.0.0",
        port=int(os.environ.get("PORT", 10000)),
        url_path=TOKEN,
        webhook_url=f"{BASE_URL}/{TOKEN}",
    )


if __name__ == "__main__":
    main()
