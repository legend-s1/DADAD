import discord
from discord.ext import commands
import sys
import os

# ضبط المسارات للوصول إلى config و services
# نفترض أن الهيكل هو: LEGEND-shift/web/cogs/voice.py
# نحتاج العودة مجلدين للوراء للوصول إلى الجذر
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

try:
    import config
    from web.services.voice_channel_service import voice_service
except ImportError:
    # محاولة استيراد بديلة إذا اختلف مسار التشغيل
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../')))
    import config
    from web.services.voice_channel_service import voice_service

class Voice(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        print("✅ Voice Cog: Scanning voice channels...")
        # فحص أولي عند التشغيل لاستعادة حالة الموجودين
        for guild in self.bot.guilds:
            if guild.id == config.GUILD_ID:
                for channel_id in config.ALLOWED_VOICE_CHANNEL_IDS:
                    channel = guild.get_channel(channel_id)
                    if channel:
                        for member in channel.members:
                            voice_service.add_user(str(member.id))
                            voice_service.resume_shift(str(member.id))
        print("✅ Voice Cog: Scan complete.")

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        user_id = str(member.id)
        
        # 1. حالة الدخول لروم مسموح (أو الانتقال إليه)
        if after.channel and after.channel.id in config.ALLOWED_VOICE_CHANNEL_IDS:
            if not voice_service.is_user_in_voice(user_id):
                voice_service.add_user(user_id)
                # الشخص دخل/رجع للروم -> استئناف الشفت
                voice_service.resume_shift(user_id)

        # 2. حالة الخروج من روم مسموح (أو الانتقال لروم غير مسموح)
        elif (before.channel and before.channel.id in config.ALLOWED_VOICE_CHANNEL_IDS) and \
             (not after.channel or after.channel.id not in config.ALLOWED_VOICE_CHANNEL_IDS):
            
            voice_service.remove_user(user_id)
            # الشخص خرج -> إيقاف مؤقت
            voice_service.pause_shift(user_id)

async def setup(bot):
    await bot.add_cog(Voice(bot))