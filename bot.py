import discord
from discord.ext import commands, tasks
import os
import asyncio
import logging
import config
import threading
import uvicorn  # لإطلاق الموقع

logging.basicConfig(level=logging.INFO)

intents = discord.Intents.all()
bot = commands.Bot(command_prefix='!', intents=intents)

# --------- Launch FastAPI site in parallel ---------

def start_web():
    """Runs the FastAPI server (defined in web.main) on a separate thread."""
    uvicorn.run("web.main:app", host="0.0.0.0", port=8000, reload=False, log_level="info")

# Start the web server in a daemon thread so it stops with the program
web_thread = threading.Thread(target=start_web, daemon=True)
web_thread.start()

# -------------------------------------------------------

@bot.event
async def on_ready():
    print("Bot ready!")
    try:
        synced_commands = await bot.tree.sync()
        print(f"Synced {len(synced_commands)} commands.")

    except Exception as e:
        print("An error occurred:", e)
    

async def load():
    for folder in ["cogs"]:
        for filename in os.listdir(f"./{folder}"):
            if filename.endswith(".py"):
                await bot.load_extension(f"{folder}.{filename[:-3]}")

async def main():
    async with bot:
        await load()
        await bot.start(config.TOKEN)

asyncio.run(main())
