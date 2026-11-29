"""Обработка Telegram Business: подключение, новые/изменённые/удалённые сообщения."""
import logging

from aiogram import Bot, Router
from aiogram.types import BusinessConnection, BusinessMessagesDeleted, Message

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from .. import texts as t
from ..access import get_access
from ..config import Config
from ..db import Database, StoredMessage
from ..media import MEDIA_LABELS, TIMED_TITLES, TIMED_TYPES, extract_media, send_media

router = Router(name="business")
log = logging.getLogger(__name__)


async def _can_notify(bot: Bot, db: Database, config: Config, owner_id: int) -> bool:
    """Есть ли доступ. Если закончился — один раз предупреждаем."""
    if (await get_access(db, config, owner_id)).active:
        return True
    _, _, notified = await db.get_access_row(owner_id)
    if not notified:
        await db.set_expired_notified(owner_id)
        try:
            await bot.send_message(owner_id, t.EXPIRED, reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="Продлить ⭐", callback_data="nav:plans")]]
            ))
        except Exception as e:
            log.warning("Не удалось предупредить %s: %s", owner_id, e)
    return False


def _name(m: Message) -> str:
    return m.from_user.full_name if m.from_user else (m.chat.full_name or "Собеседник")


def _stored(message: Message, created_at: int | None = None) -> StoredMessage:
    media_type, file_id = extract_media(message)
    return StoredMessage(
        connection_id=message.business_connection_id,
        chat_id=message.chat.id,
        message_id=message.message_id,
        from_id=message.from_user.id if message.from_user else None,
        from_name=_name(message),
        text=message.text or message.caption,
        media_type=media_type,
        file_id=file_id,
        created_at=created_at or int(message.date.timestamp()),
    )


@router.business_connection()
async def on_connection(bc: BusinessConnection, bot: Bot, db: Database) -> None:
    await db.upsert_connection(bc.id, bc.user.id, bc.is_enabled)
    try:
        await bot.send_message(bc.user_chat_id, t.CONNECTED if bc.is_enabled else t.DISCONNECTED)
    except Exception as e:  # пользователь мог не запускать бота
        log.warning("Не удалось уведомить %s: %s", bc.user.id, e)


@router.business_message()
async def on_business_message(message: Message, bot: Bot, db: Database, config: Config) -> None:
    owner_id = await db.get_connection_owner(message.business_connection_id)
    if owner_id is None:
        return
    # Сообщение владельца: проверяем, не ответ ли это на исчезающее медиа
    if message.from_user and message.from_user.id == owner_id:
        await _maybe_save_timed(message, bot, db, config, owner_id)
        return
    await db.save_message(_stored(message))


async def _maybe_save_timed(message: Message, bot: Bot, db: Database, config: Config, owner_id: int) -> None:
    """Исчезающие медиа не приходят боту напрямую. Если владелец ответит
    на такое сообщение, Telegram пришлёт его содержимое в reply_to_message."""
    reply = message.reply_to_message
    if not reply or (reply.from_user and reply.from_user.id == owner_id):
        return
    media_type, file_id = extract_media(reply)
    if media_type not in TIMED_TYPES:
        return
    # обычное медиа уже лежит в кэше — значит, оно не исчезающее
    if await db.get_message(message.business_connection_id, reply.chat.id, reply.message_id):
        return
    if not (await db.get_settings(owner_id)).save_timed:
        return
    if not await _can_notify(bot, db, config, owner_id):
        return
    sender = t.who(_name(reply), reply.from_user.id if reply.from_user else None)
    caption = t.timed(sender, TIMED_TITLES[media_type])
    try:
        await send_media(bot, owner_id, media_type, file_id, caption, download=True)
    except Exception:
        log.exception("Не удалось сохранить исчезающее медиа")
        await bot.send_message(owner_id, t.TIMED_FAILED)


@router.edited_business_message()
async def on_edited(message: Message, bot: Bot, db: Database, config: Config) -> None:
    conn_id = message.business_connection_id
    owner_id = await db.get_connection_owner(conn_id)
    if owner_id is None or (message.from_user and message.from_user.id == owner_id):
        return

    old = await db.get_message(conn_id, message.chat.id, message.message_id)
    new = _stored(message, created_at=old.created_at if old else None)

    if old and (old.text != new.text or old.file_id != new.file_id):
        if (await db.get_settings(owner_id)).notify_edits and await _can_notify(bot, db, config, owner_id):
            text = t.edited(
                t.who(old.from_name, old.from_id),
                t.quote(old.text, MEDIA_LABELS.get(old.media_type)),
                t.quote(new.text, MEDIA_LABELS.get(new.media_type)),
                old.created_at,
            )
            await bot.send_message(owner_id, text[:4096])
            if old.file_id and old.file_id != new.file_id:
                try:
                    await send_media(bot, owner_id, old.media_type, old.file_id, "<i>до замены</i>")
                except Exception as e:
                    log.warning("Не удалось отправить старое медиа: %s", e)

    await db.save_message(new)


@router.deleted_business_messages()
async def on_deleted(event: BusinessMessagesDeleted, bot: Bot, db: Database, config: Config) -> None:
    owner_id = await db.get_connection_owner(event.business_connection_id)
    if owner_id is None:
        return
    notify = (await db.get_settings(owner_id)).notify_deletes

    found: list[StoredMessage] = []
    for mid in event.message_ids:
        old = await db.get_message(event.business_connection_id, event.chat.id, mid)
        if old:
            found.append(old)
            await db.delete_message(event.business_connection_id, event.chat.id, mid)
    if not notify or not found or not await _can_notify(bot, db, config, owner_id):
        return

    found.sort(key=lambda m: m.message_id)
    sender = t.who(found[0].from_name, found[0].from_id)

    # Одно сообщение — подробно, с медиа
    if len(found) == 1:
        m = found[0]
        if m.file_id and await _try_send_media(
            bot, owner_id, m, t.deleted_caption(sender, m.text, m.created_at)
        ):
            return
        quoted = t.quote(m.text, MEDIA_LABELS.get(m.media_type))
        await bot.send_message(owner_id, t.deleted(sender, quoted, m.created_at)[:4096])
        return

    # Несколько — одним списком, файлы следом
    items = [(m.created_at, m.text, MEDIA_LABELS.get(m.media_type)) for m in found]
    while items:
        part = items[:40]
        items = items[40:]
        await bot.send_message(owner_id, t.deleted_bulk(sender, part)[:4096])
    for m in found:
        if m.file_id:
            caption = f"<i>{t.when(m.created_at)}</i>" + (f"\n{t.esc(m.text)}" if m.text else "")
            await _try_send_media(bot, owner_id, m, caption)


async def _try_send_media(bot: Bot, chat_id: int, m: StoredMessage, caption: str | None) -> bool:
    try:
        await send_media(bot, chat_id, m.media_type, m.file_id, caption)
        return True
    except Exception as e:
        log.warning("Не удалось переслать удалённое медиа: %s", e)
        return False
