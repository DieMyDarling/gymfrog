"""Exercise the Telegram setup command without calling a real bot."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import register
from app.config import Settings


@pytest.fixture
def registration(monkeypatch):
    settings = Settings(
        database_url="unused", bot_token="synthetic", webhook_secret="x" * 48,
        app_url="https://example.org/fitness/app/", allowed_users=(101,),
    )
    monkeypatch.setattr(register.Settings, "load", lambda: settings)
    client = AsyncMock()
    config = MagicMock()
    config.json.return_value = {"preview": False}
    client.get.return_value = config
    client.__aenter__.return_value = client
    monkeypatch.setattr(register.httpx, "AsyncClient", lambda **kwargs: client)
    bot = AsyncMock()
    bot.__aenter__.return_value = bot
    bot.get_me.return_value = SimpleNamespace(username="example")
    monkeypatch.setattr(register, "Bot", lambda token: bot)
    return bot, config


def test_setup_publishes_commands_and_verifies_webhook(registration):
    bot, _ = registration
    url = "https://example.org/telegram/fitness"
    bot.get_webhook_info.side_effect = [SimpleNamespace(url=""), SimpleNamespace(url=url)]
    asyncio.run(register.register())
    assert bot.set_my_commands.await_count == 3
    bot.set_webhook.assert_awaited_once_with(
        url=url, secret_token="x" * 48, allowed_updates=["message", "callback_query"],
        drop_pending_updates=False,
    )


def test_setup_refuses_unrelated_webhook_and_preview(registration):
    bot, config = registration
    bot.get_webhook_info.return_value = SimpleNamespace(url="https://example.net/another")
    with pytest.raises(ValueError, match="another webhook"):
        asyncio.run(register.register())
    config.json.return_value = {"preview": True}
    with pytest.raises(ValueError, match="Telegram mode"):
        asyncio.run(register.register())
    bot.set_webhook.assert_not_awaited()
    bot.set_my_commands.assert_not_awaited()
