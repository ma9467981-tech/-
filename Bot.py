import os
import re
import yt_dlp
import requests
import hashlib
import asyncio
import static_ffmpeg # مهم جداً لتشغيل التحويل في السيرفرات المجانية

# تفعيل مسارات ffmpeg برمجياً
static_ffmpeg.add_paths()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ⚠️ ضع التوكن الخاص بك هنا
BOT_TOKEN = "8755499480:AAHorRvlTMEyCI3BdWFZ-UWTatY1A-QfD70"

os.makedirs("downloads", exist_ok=True)

user_links = {}
cache = {}
active_downloads = set() # مجموعة لمنع المستخدم من تحميل فيديوهات في نفس الوقت
download_progress = {}

HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

# كيبورد الرد السفلي الدائم
main_keyboard = ReplyKeyboardMarkup(
    [["🚀 البداية", "ℹ️ معلومات البوت"]],
    resize_keyboard=True,
    is_persistent=True
)

def extract_url(text):
    urls = re.findall(r'(https?://[^\s]+)', text)
    return urls[0] if urls else None

def expand_url(url):
    try:
        r = requests.get(url, headers=HEADERS, allow_redirects=True, timeout=5)
        return r.url
    except:
        return url

def tiktok_api(url):
    try:
        api = f"https://tikwm.com/api/?url={url}"
        r = requests.get(api).json()
        return r['data']['play']
    except:
        return None

def download_yt(url, mode="video", download_id=None):
    def progress_hook(d):
        if d['status'] == 'downloading' and download_id:
            percent = d.get('_percent_str', 'N/A').strip()
            # تنظيف أكواد الألوان لتبدو نظيفة
            percent = re.sub(r'\x1b\[[0-9;]*m', '', percent)
            download_progress[download_id] = f"النسبة: {percent}"

    ydl_opts = {
        'format': 'best',
        'outtmpl': f'downloads/{download_id}.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'progress_hooks': [progress_hook] if download_id else [],
    }
    if mode == "audio":
        ydl_opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }]
        })

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)

async def progress_updater(msg, download_id, user_id):
    last_text = ""
    while user_id in active_downloads:
        await asyncio.sleep(5) # تحديث النسبة كل 5 ثواني كما طلبت
        if download_id in download_progress:
            current_text = f"⏳ عم نشفط الفيديو يا غالي... خليك صبور...\n\n{download_progress[download_id]}"
            if current_text != last_text:
                try:
                    await msg.edit_text(current_text)
                    last_text = current_text
                except: pass

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # تنظيف أي كيبورد قديم كان معلق عند المستخدم
    await update.message.reply_text("جاري تنظيف الواجهة...", reply_markup=ReplyKeyboardRemove())
    await update.message.reply_text(
        "أهلين يا ملك! نورت البوت الأسطوري 🌹\n\nزت الرابط هون واترك الباقي عليي. البوت صار جاهز "
        "ونظفنا كل القوائم القديمة. شو بدنا نحمل اليوم؟",
        reply_markup=main_keyboard
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user_id = update.message.from_user.id

    if text == "🚀 البداية":
        await start(update, context)
        return
    elif text == "ℹ️ معلومات البوت":
        await update.message.reply_text("هاد البوت هو "
                                        "أقوى وحش تحميل بالمنطقة! 🚀\nبيجبلك الفيديو من وين ما كان وبأعلى جودة ممكنة.")
        return

    # منع التحميل المزدوج
    if user_id in active_downloads:
        await update.message.reply_text("طول بالك يا وحش! عم نخلص الفيديو الأول، بس يخلص ابعت الرابط التاني فوراً.")
        return

    url = extract_url(text)
    if not url:
        await update.message.reply_text("يا كبير، وين الرابط؟ ما وصلني شي!")
        return

    msg = await update.message.reply_text("🔍 عم شيك على الرابط... ثواني وبكون عندك.")
    url = await asyncio.to_thread(expand_url, url)
    user_links[user_id] = url

    keyboard = [[InlineKeyboardButton("🎬 تحميل فيديو", callback_data="video"), 
                 InlineKeyboardButton("🎵 تحميل صوت", callback_data="audio")]]

    await msg.edit_text("✅ تمام لقطناه! شو الترتيب؟", reply_markup=InlineKeyboardMarkup(keyboard))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    url = user_links.get(user_id)
    choice = query.data

    if not url or user_id in active_downloads: return

    active_downloads.add(user_id)
    download_id = hashlib.md5((url + choice).encode()).hexdigest()
    msg = await query.message.reply_text("🚀 توكلنا على الله.. بدأنا العملية!")

    if download_id in cache:
        try:
            if choice == "audio": await query.message.reply_audio(audio=cache[download_id])
            else: await query.message.reply_video(video=cache[download_id])
            await msg.edit_text("✅ جاهز مجهز من الكاش! تفضل يا كبير.")
            active_downloads.remove(user_id)
            return
        except: pass

    updater_task = asyncio.create_task(progress_updater(msg, download_id, user_id))
    file_path = None
    try:
        if "tiktok" in url and choice == "video":
            video_url = await asyncio.to_thread(tiktok_api, url)
            if video_url:
                res = await asyncio.to_thread(requests.get, video_url)
                file_path = f"downloads/{download_id}.mp4"
                with open(file_path, "wb") as f: f.write(res.content)
        
        if not file_path:
            file_path = await asyncio.to_thread(download_yt, url, choice, download_id)

        updater_task.cancel()
        await msg.edit_text("⬆️ خلصنا تحميل! هلا عم نرفعه عالشاشة... ثواني.")
        
        if choice == "audio":
            sent = await query.message.reply_audio(audio=open(file_path, "rb"))
            cache[download_id] = sent.audio.file_id
        else:
            sent = await query.message.reply_video(video=open(file_path, "rb"), supports_streaming=True)
            cache[download_id] = sent.video.file_id
        
        await msg.edit_text("✅ كفو! طلبك صار عندك. بدك شي تاني؟")
    except Exception:
        await msg.edit_text("❌ عذراً يا غالي، شكل الرابط محمي زيادة أو الموقع فيه مشكلة.")
    finally:
        updater_task.cancel()
        if user_id in active_downloads: active_downloads.remove(user_id)
        if file_path and os.path.exists(file_path): os.remove(file_path)

if __name__ == '__main__':
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(button))
    app.run_polling()
