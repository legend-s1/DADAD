import discord
from discord.ext import commands
from datetime import datetime

class Messages(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        print("✅ Messages Cog loaded.")

    async def send_dm_to_user(self, user_id: int, content: str):
        """دالة لإرسال رسالة خاصة للمستخدم بتنسيق Embed"""
        try:
            user = await self.bot.fetch_user(user_id)
            if not user:
                return {"success": False, "error": "المستخدم غير موجود في ديسكورد"}
            
            # محاولة فتح قناة خاصة إذا لم تكن مفتوحة
            if user.dm_channel is None:
                await user.create_dm()

            embed = discord.Embed(
                title="🔔 تنبيه إداري",
                description=content,
                color=0x5865F2 # لون ديسكورد الأزرق
            )
            embed.set_footer(text="نظام إدارة الشفتات")
            embed.timestamp = datetime.now()
            
            await user.send(embed=embed)
            return {"success": True}
        except discord.Forbidden:
            return {"success": False, "error": "لا يمكن إرسال رسالة لهذا المستخدم (الخاص مغلق)"}
        except Exception as e:
            return {"success": False, "error": str(e)}

async def setup(bot):
    await bot.add_cog(Messages(bot))