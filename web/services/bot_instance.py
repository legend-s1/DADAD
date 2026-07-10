# هذا الملف يعمل كجسر للوصول للبوت من داخل الموقع (API)
class BotService:
    _bot = None

    @classmethod
    def set_bot(cls, bot):
        cls._bot = bot

    @classmethod
    def get_bot(cls):
        return cls._bot

bot_holder = BotService