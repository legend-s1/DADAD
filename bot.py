import discord
from discord.ext import commands
import os
import asyncio
import logging
import config
import threading
import uvicorn
import sys

# التأكد من أن المسار الحالي مضاف للوصول للمجلدات الفرعية
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# استيراد خدمة ربط البوت بالموقع (الجسر)
try:
    from web.services.bot_instance import bot_holder 
except ImportError:
    # محاولة استيراد بديلة في حال اختلف مسار التشغيل
    sys.path.append(os.path.join(os.path.dirname(__file__), 'web'))
    from services.bot_instance import bot_holder

logging.basicConfig(level=logging.INFO)

intents = discord.Intents.all()
bot = commands.Bot(command_prefix='!', intents=intents)

# --------- تشغيل الموقع (Web Server) ---------
def start_web():
    # إضافة مجلد web للمسار ليتمكن uvicorn من رؤيته
    web_path = os.path.join(os.path.dirname(__file__), 'web')
    if web_path not in sys.path:
        sys.path.insert(0, web_path)
    
    # تشغيل السيرفر
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False, log_level="warning")

web_thread = threading.Thread(target=start_web, daemon=True)
web_thread.start()
# ---------------------------------------------

@bot.event
async def on_ready():
    print(f"✅ Bot Logged in as: {bot.user}")
    
    # ربط البوت بالخدمة لاستخدامه في الموقع
    bot_holder.set_bot(bot)
    print("✅ Bot instance linked to Web Service.")
    
    # تحميل الـ Cogs (الوحدات النمطية)
    # تأكد من وجود الملفات في:
    # web/cogs/messages.py
    # web/cogs/voice.py
    initial_extensions = [
        "web.cogs.messages",
        "web.cogs.voice"
    ]

    for extension in initial_extensions:
        try:
            await bot.load_extension(extension)
            print(f"✅ Loaded extension: {extension}")
        except Exception as e:
            print(f"❌ Failed to load extension {extension}: {e}")

    await bot.tree.sync()
    print("✅ Command tree synced.")

async def main():
    async with bot:
        await bot.start(config.TOKEN)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass