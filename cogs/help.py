from discord.ext import commands
import discord

class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name='LEhelp')
    @commands.has_permissions(administrator=True)
    async def myhelp(self, ctx):
        embed = discord.Embed(
            title="🆘 Available Commands",
            description="Here are the commands you can use:",
            color=discord.Color.blue()  # يمكنك تغيير اللون حسب الرغبة
        )
        
        # مجموعة لتخزين الأوامر بناءً على الفئات
        command_groups = {}

        for command in self.bot.commands:
            if command.hidden:  # تجاهل الأوامر المخفية
                continue
            
            cog_name = command.cog_name or "No Category"
            # إضافة الأمر إلى مجموعة الفئة المناسبة
            if cog_name not in command_groups:
                command_groups[cog_name] = []
            command_groups[cog_name].append(command)

        # إضافة الأوامر إلى الرسالة المدمجة
        for cog_name, commands in command_groups.items():
            # إضافة الفئة
            embed.add_field(name=f"**{cog_name}**", value="\n".join([f"!{cmd.name}" for cmd in commands]), inline=False)

            # إذا كنت ترغب في إضافة الفئة أسفل الأوامر، يمكنك إضافة الفئة مرة واحدة فقط:
            # embed.add_field(name="\u200b", value=f"({cog_name})", inline=False)

        embed.set_footer(text="t._")
        await ctx.send(embed=embed)

async def setup(bot):
    bot.remove_command('help')  # تعطيل الأمر الافتراضي
    await bot.add_cog(Help(bot))