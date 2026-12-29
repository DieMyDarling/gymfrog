"""Configure the operator's Telegram bot explicitly after HTTPS is available."""
import asyncio
import re
from urllib.parse import urlsplit

import httpx
from aiogram import Bot
from aiogram.types import BotCommand, MenuButtonCommands

from .bot_commands import commands
from .config import Settings


async def register():
    settings = Settings.load()
    url = urlsplit(settings.app_url)
    if settings.preview or url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Use Telegram mode with a public HTTPS origin")
    if url.path != "/fitness/app/" or url.query or url.fragment:
        raise ValueError("FITNESS_APP_URL must end with /fitness/app/")
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", settings.webhook_secret):
        raise ValueError("Use a random 32–256 character webhook secret")
    origin = f"https://{url.netloc}"
    webhook = origin + "/telegram/fitness"
    async with httpx.AsyncClient(base_url=origin, timeout=12) as client:
        config = await client.get("/fitness/api/v1/config")
        config.raise_for_status()
        if config.json().get("preview") is not False:
            raise ValueError("Public endpoint must run in Telegram mode")
        (await client.get("/fitness/app/")).raise_for_status()
    async with Bot(settings.bot_token) as bot:
        identity = await bot.get_me()
        current = await bot.get_webhook_info()
        if current.url and current.url != webhook:
            raise ValueError("The bot already uses another webhook")
        for language in (None, "ru", "en"):
            items = [BotCommand(**entry) for entry in commands(language or "ru")]
            await bot.set_my_commands(commands=items, language_code=language)
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        await bot.set_webhook(url=webhook, secret_token=settings.webhook_secret,
                              allowed_updates=["message", "callback_query"],
                              drop_pending_updates=False)
        if (await bot.get_webhook_info()).url != webhook:
            raise RuntimeError("Webhook verification failed")
        print(f"Configured @{identity.username}")


if __name__ == "__main__":
    asyncio.run(register())
