"""One supervised consumer, durable inbox/outbox; no webhook registration on start."""
import asyncio
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import select, text

from .config import Settings
from .db import Inbox, Outbox, ServiceState, database, now
from .chat_dialog import process
from .chat_delivery import dispatch_due


async def acknowledge(bot, query_id):
    try:
        await bot.answer_callback_query(query_id, request_timeout=3)
    except TelegramAPIError:
        pass  # The persisted action is independent of Telegram's short-lived spinner.


@contextmanager
def worker_lease(engine):
    # A session lock must not leak back to a pool, even after cancellation.
    with engine.connect() as conn:
        conn.execution_options(isolation_level="AUTOCOMMIT")
        conn.detach()
        if not conn.scalar(text('SELECT pg_try_advisory_lock(763912510)')):
            raise RuntimeError('Fitness worker is already running')

        def check_owner():
            # Never reacquire here. A reconnected session must exit this loop.
            if not conn.scalar(text("""
                SELECT EXISTS (SELECT 1 FROM pg_locks
                 WHERE pid=pg_backend_pid() AND locktype='advisory' AND granted
                 AND mode='ExclusiveLock' AND classid=0 AND objid=763912510 AND objsubid=1)
            """)):
                raise RuntimeError('Fitness worker lost its session lock')

        yield check_owner


async def main():
    settings = Settings.load()
    if settings.preview or not settings.bot_token or not settings.app_url.startswith('https://'):
        raise RuntimeError('Worker requires configured production bot and HTTPS app URL')
    engine, factory = database(settings.database_url)
    with worker_lease(engine) as check_owner:
        async with Bot(settings.bot_token) as bot:
            while True:
                check_owner()
                callbacks = []
                with factory.begin() as session:
                    for inbox in session.scalars(select(Inbox).where(Inbox.processed == 0).order_by(Inbox.id).limit(20).with_for_update(skip_locked=True)):
                        reply = process(session, inbox.payload, settings)
                        callback_id = (inbox.payload.get('callback_query') or {}).get('id')
                        if callback_id:
                            callbacks.append(callback_id)
                        if reply:
                            session.add(Outbox(id=inbox.id, payload=reply))
                        inbox.processed = 1
                        inbox.payload = {'update_id': inbox.id}  # Do not retain private message content.
                if callbacks:
                    check_owner()
                    await asyncio.gather(*(acknowledge(bot, query_id) for query_id in callbacks))
                    check_owner()
                await dispatch_due(factory,bot,settings)
                with factory.begin() as session:
                    out = session.scalar(select(Outbox).where(Outbox.state == 'pending', Outbox.due_at <= now()).order_by(Outbox.id).limit(1).with_for_update(skip_locked=True))
                    if out:
                        check_owner()
                        out.attempts += 1
                        payload = dict(out.payload)
                        app_url = payload.pop('app_url', None)
                        markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='Открыть тренировки', web_app=WebAppInfo(url=app_url))]]) if app_url else None
                        try:
                            await bot.send_message(**payload, reply_markup=markup)
                            out.state, out.payload = 'sent', {}
                        except TelegramRetryAfter as exc:
                            out.due_at = now() + timedelta(seconds=exc.retry_after + 1)
                            out.error_code = 'rate_limit'
                        except (TelegramForbiddenError, TelegramBadRequest):
                            out.state, out.error_code, out.payload = 'failed', 'telegram_rejected', {}
                        except Exception:
                            # Delivery may have succeeded before a timeout; do not promise exactly-once.
                            out.error_code = 'delivery_unknown'
                            out.due_at = now() + timedelta(seconds=min(300, 2 ** min(out.attempts, 8)))
                            if out.attempts >= 6:
                                out.state, out.payload = 'failed', {}
                with factory.begin() as session:
                    session.merge(ServiceState(name='worker', updated_at=now()))
                Path('/tmp/fitness-worker-heartbeat').touch()
                await asyncio.sleep(.5)


if __name__ == '__main__':
    asyncio.run(main())
