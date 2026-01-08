import sqlite3
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import config

DB_PATH = 'shifts.db'

def setup_database():
    """Create the shifts table if it doesn't exist"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS shifts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            admin_name TEXT,
            start TEXT,
            end TEXT
        )
        """
    )
    conn.commit()
    conn.close()

# Initialize DB as soon as the module is imported
setup_database()

TIME_FORMAT = '%Y-%m-%d %H:%M'  # expected user input / display format

class ShiftCog(commands.Cog):
    """Cog that manages admin shifts"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # -------------- Utility methods --------------
    @staticmethod
    def _parse_datetime(dt_str: str) -> datetime:
        """Parse a datetime string in the expected TIME_FORMAT"""
        return datetime.strptime(dt_str, TIME_FORMAT)

    @staticmethod
    def _format_datetime(dt: datetime) -> str:
        return dt.strftime(TIME_FORMAT)

    @staticmethod
    def _db_execute(query: str, params: tuple = (), fetch: bool = False):
        """Helper to execute a query synchronously but off the event loop."""
        def _inner():
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute(query, params)
            if fetch:
                rows = c.fetchall()
            else:
                rows = None
            conn.commit()
            conn.close()
            return rows
        return asyncio.get_event_loop().run_in_executor(None, _inner)

    # -------------- Slash commands --------------

    @app_commands.command(name="addshift", description="أضف شيفت لإداري")
    @app_commands.checks.has_permissions(administrator=True)
    async def add_shift(
        self,
        interaction: discord.Interaction,
        admin: discord.Member,
        start: str,
        end: str,
    ):
        """Add a new shift for an admin.

        Parameters
        ----------
        admin : discord.Member
            The administrator who will take the shift.
        start : str
            Start datetime in the format YYYY-MM-DD HH:MM (24h).
        end : str
            End datetime in the same format.
        """
        await interaction.response.defer(ephemeral=True)

        # Validate datetimes
        try:
            start_dt = self._parse_datetime(start)
            end_dt = self._parse_datetime(end)
        except ValueError:
            await interaction.followup.send("❌ صيغة الوقت غير صحيحة. استخدم YYYY-MM-DD HH:MM", ephemeral=True)
            return

        if end_dt <= start_dt:
            await interaction.followup.send("❌ يجب أن يكون وقت النهاية بعد وقت البداية", ephemeral=True)
            return

        # Check for overlap with existing shifts for that admin
        overlap_query = (
            "SELECT id FROM shifts WHERE admin_id = ? AND NOT (end <= ? OR start >= ?)"
        )
        overlapping = await self._db_execute(
            overlap_query,
            (
                admin.id,
                self._format_datetime(start_dt),
                self._format_datetime(end_dt),
            ),
            fetch=True,
        )

        if overlapping:
            await interaction.followup.send("❌ الشيفت يتعارض مع شيفت آخر لهذا الإداري", ephemeral=True)
            return

        # Insert the shift
        insert_q = "INSERT INTO shifts (admin_id, admin_name, start, end) VALUES (?, ?, ?, ?)"
        await self._db_execute(
            insert_q,
            (
                admin.id,
                str(admin),
                self._format_datetime(start_dt),
                self._format_datetime(end_dt),
            ),
        )

        await interaction.followup.send(f"✅ تم إضافة الشيفت لـ {admin.mention}", ephemeral=True)

    @app_commands.command(name="myshifts", description="عرض شيفتاتك")
    async def my_shifts(self, interaction: discord.Interaction):
        """Display shifts for the invoking user."""
        await interaction.response.defer(ephemeral=True)
        query = "SELECT start, end FROM shifts WHERE admin_id = ? ORDER BY start"
        rows = await self._db_execute(query, (interaction.user.id,), fetch=True)

        if not rows:
            await interaction.followup.send("لا يوجد شيفتات مسجلة.", ephemeral=True)
            return

        msg_lines = [f"• {start} → {end}" for start, end in rows]
        await interaction.followup.send("\n".join(msg_lines), ephemeral=True)

    @app_commands.command(name="listshifts", description="عرض كل الشيفتات المستقبلية")
    @app_commands.checks.has_permissions(administrator=True)
    async def list_shifts(self, interaction: discord.Interaction):
        """List all upcoming shifts (admins only)."""
        await interaction.response.defer(ephemeral=True)
        now_fmt = self._format_datetime(datetime.utcnow())
        query = "SELECT admin_name, start, end FROM shifts WHERE end >= ? ORDER BY start"
        rows = await self._db_execute(query, (now_fmt,), fetch=True)

        if not rows:
            await interaction.followup.send("لا توجد شيفتات مستقبلية.", ephemeral=True)
            return

        msg_lines = [f"• {admin_name} | {start} → {end}" for admin_name, start, end in rows]
        await interaction.followup.send("\n".join(msg_lines), ephemeral=True)


async def setup(bot):
    await bot.add_cog(ShiftCog(bot))
