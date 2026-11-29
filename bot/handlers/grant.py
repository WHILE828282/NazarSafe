"""Выдача безлимита по секретному коду.

Пишешь боту код (GRANT_CODE из .env) → бот просит ID → присылаешь ID
(или пересылаешь сообщение человека) → у него безлимит навсегда.
«-ID» — забрать безлимит.
"""
import logging
import time

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import Message

from .. import texts as t
from ..access import FOREVER
from ..config import Config
from ..db import Database

router = Router(name="grant")
router.message.filter(F.chat.type == "private")
log = logging.getLogger(__name__)

WAIT_SECONDS = 300
_waiting: dict[int, float] = {}  # кто ввёл код -> до какого времени ждём ID


def _target_from(message: Message) -> tuple[int | None, bool]:
    """(ID, забрать?) из текста «123» / «-123» или из пересланного сообщения."""
    origin = message.forward_origin
    if origin is not None and getattr(origin, "sender_user", None):
        return origin.sender_user.id, False
    text = (message.text or "").strip().replace(" ", "")
    revoke = text.startswith("-")
    digits = text.lstrip("-")
    return (int(digits), revoke) if digits.isdigit() else (None, False)


@router.message(F.text | F.forward_origin)
async def on_grant(message: Message, bot: Bot, db: Database, config: Config):
    uid = message.from_user.id
    code = config.grant_code

    # 1) ввели код
    if code and message.text and message.text.strip() == code:
        _waiting[uid] = time.time() + WAIT_SECONDS
        await message.answer(t.GRANT_ASK)
        return

    # 2) ждём ID после кода
    until = _waiting.get(uid)
    if not until:
        return UNHANDLED  # обычное сообщение — пусть обработает меню
    if time.time() > until or (message.text or "").startswith("/"):
        _waiting.pop(uid, None)  # истекло или передумали — отдаём меню
        return UNHANDLED

    target, revoke = _target_from(message)
    if target is None:
        await message.answer(t.GRANT_BAD_ID)
        return
    _waiting.pop(uid, None)

    if revoke:
        await db.set_paid_until(target, int(time.time()) - 1)
        log.info("Безлимит снят: %s (by %s)", target, uid)
        await message.answer(t.grant_revoked(target))
        return

    await db.set_paid_until(target, FOREVER)
    log.info("Безлимит выдан: %s (by %s)", target, uid)
    await message.answer(t.grant_done(target))
    try:
        await bot.send_message(target, t.GRANT_NOTIFY)
    except Exception:
        # человек ещё не запускал бота — доступ всё равно уже выдан
        await message.answer(t.GRANT_NOT_NOTIFIED)
