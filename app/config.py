import os
from dataclasses import dataclass
from pathlib import Path


def secret(name: str) -> str:
    path = os.getenv(name + '_FILE')
    return Path(path).read_text().strip() if path else os.getenv(name, '')


@dataclass(frozen=True)
class Settings:
    database_url: str
    bot_token: str = ''
    webhook_secret: str = ''
    app_url: str = ''
    preview: bool = False
    allowed_users: tuple[int, ...] = ()

    @classmethod
    def load(cls):
        result = cls(
            database_url=secret('FITNESS_DATABASE_URL'),
            bot_token=secret('FITNESS_BOT_TOKEN'),
            webhook_secret=secret('FITNESS_WEBHOOK_SECRET'),
            app_url=os.getenv('FITNESS_APP_URL', ''),
            preview=os.getenv('FITNESS_PREVIEW') == '1',
            allowed_users=tuple(int(v) for v in os.getenv('FITNESS_ALLOWED_USERS', '').split(',') if v),
        )
        if result.preview and (result.bot_token or result.webhook_secret):
            raise RuntimeError('Preview cannot use Telegram credentials')
        if not result.database_url:
            raise RuntimeError('FITNESS_DATABASE_URL is required')
        if not result.preview and (not result.bot_token or not result.allowed_users):
            raise RuntimeError('Production requires bot credentials and an explicit pilot allowlist')
        return result
