"""Deliver the latest screen and reuse its Telegram message whenever possible."""
from datetime import timedelta
from pathlib import Path
import time

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter, TelegramNetworkError, TelegramServerError
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaVideo, WebAppInfo
from sqlalchemy import select

from .chat_dialog import render
from .db import ChatScreen, User, Workout, now


def markup(view, url):
    rows = []
    for i, row in enumerate(view['rows']):
        buttons = []
        for j, btn in enumerate(row):
            if btn['action'] == 'app':
                buttons.append(InlineKeyboardButton(text=btn['label'],web_app=WebAppInfo(url=url)))
            else:
                buttons.append(InlineKeyboardButton(text=btn['label'],callback_data=f"gf.{view['keyboard']}.{i}.{j}"))
        rows.append(buttons)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def media_file(path):
    return FSInputFile(Path(__file__).resolve().parents[1]/'frontend/dist/exercises'/Path(path).name)


async def deliver(bot,screen,url):
    view = screen.card
    media = view.get('media')
    common = {'chat_id':screen.user_id,'reply_markup':markup(view,url)}
    text = view['text']
    existing = screen.message_id
    if existing:
        try:
            if media and media != screen.media:
                await bot.edit_message_media(**common,message_id=existing,
                    media=InputMediaVideo(media=media_file(media),caption=text,supports_streaming=True))
                screen.media = media
                return
            if media:
                await bot.edit_message_caption(**common,message_id=existing,caption=text)
                return
            if not screen.media:
                await bot.edit_message_text(**common,message_id=existing,text=text)
                return
            # Telegram cannot remove video from a media message.
        except TelegramBadRequest as exc:
            error = exc.message.lower()
            if 'message is not modified' in error:
                screen.media = media
                return
            if not any(reason in error for reason in ('message to edit not found', "can't be edited", 'there is no media', 'there is no text')):
                raise
    if media:
        sent = await bot.send_video(**common, video=media_file(media),caption=text,supports_streaming=True)
    else:
        sent = await bot.send_message(**common,text=text)
    screen.message_id,screen.media = sent.message_id,media
    if existing:
        try:
            await bot.delete_message(chat_id=screen.user_id,message_id=existing)
        except (TelegramBadRequest,TelegramForbiddenError,TelegramNetworkError,TelegramServerError,TelegramRetryAfter):
            pass  # The old keyboard is also invalidated by message ID.


async def dispatch_due(factory,bot,settings):
    # One consumer owns delivery. Keep Telegram I/O out of workout transactions.
    with factory.begin() as db:
        screen = db.scalar(select(ChatScreen).where(ChatScreen.due_at <= now())
            .order_by(ChatScreen.due_at).limit(1).with_for_update(skip_locked=True))
        if not screen:
            return
        if screen.user_id not in settings.allowed_users:
            screen.due_at = None
            return
        if screen.delivered == screen.revision:
            render(db,screen,db.get(User,screen.user_id),time.time())
        if screen.delivered != screen.revision:
            try:
                await deliver(bot,screen,settings.app_url)
            except TelegramForbiddenError:
                screen.due_at = None
                return
            except TelegramRetryAfter as exc:
                screen.due_at = now()+timedelta(seconds=exc.retry_after+1)
                return
            except (TelegramNetworkError,TelegramServerError):
                screen.due_at = now()+timedelta(seconds=4)
                return
            except TelegramBadRequest:
                # If Telegram rejects a clip, keep workout controls usable.
                if screen.card.get('media'):
                    screen.card = {**screen.card,'media':None,'text':screen.card['text']+('\nWatch the video in the mini app.' if db.get(User,screen.user_id).language=='en' else '\nВидео доступно в миниаппке.')}
                    screen.due_at = now()+timedelta(seconds=1)
                else:
                    screen.due_at = None
                return
            screen.delivered = screen.revision
        workout = db.get(Workout,screen.route['wid']) if screen.route.get('wid') else None
        screen.due_at = None
        if workout and workout.status in ('active','paused'):
            clock = time.time()
            deadlines = [clock+4, workout.body.get('rest_end_at') or 0,
                         (workout.body.get('bout') or {}).get('started_at',0)]
            screen.due_at = now()+timedelta(seconds=max(.1,min(t for t in deadlines if t>clock)-clock))
