"""Личка с ботом: одно сообщение-меню, по которому переходят кнопками."""
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from pathlib import Path

from aiogram.types import (
    CallbackQuery, FSInputFile, InlineKeyboardButton as Btn, InlineKeyboardMarkup, Message,
)

from .. import texts as t
from ..config import Config
from ..db import Database, UserSettings

router = Router(name="user")

BANNER = Path(__file__).resolve().parents[2] / "assets" / "banner.png"
_banner_id: str | None = None  # после первой отправки шлём по file_id
router.message.filter(F.chat.type == "private")


def kb(*rows: list[Btn]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


BACK = [Btn(text="← Назад", callback_data="nav:home")]


def home_kb(connected: bool) -> InlineKeyboardMarkup:
    if connected:
        return kb([Btn(text="Уведомления", callback_data="nav:settings"),
                   Btn(text="Как это работает", callback_data="nav:about")])
    return kb([Btn(text="Как подключить", callback_data="nav:howto")],
              [Btn(text="Как это работает", callback_data="nav:about")])


def settings_kb(s: UserSettings) -> InlineKeyboardMarkup:
    def row(label: str, on: bool, field: str) -> list[Btn]:
        return [Btn(text=f"{label}  {'●' if on else '○'}", callback_data=f"t:{field}")]

    return kb(
        row("Удалённые", s.notify_deletes, "notify_deletes"),
        row("Изменённые", s.notify_edits, "notify_edits"),
        row("С таймером", s.save_timed, "save_timed"),
        BACK,
    )


async def render(page: str, user_id: int, db: Database, bot: Bot) -> tuple[str, InlineKeyboardMarkup]:
    if page == "howto":
        me = await bot.me()
        return t.howto(me.username), kb(BACK)
    if page == "about":
        return t.ABOUT, kb(BACK)
    if page == "settings":
        return t.SETTINGS, settings_kb(await db.get_settings(user_id))
    connected = await db.is_connected(user_id)
    return t.home(connected), home_kb(connected)


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, bot: Bot) -> None:
    await db.ensure_user(message.from_user.id)
    text, markup = await render("home", message.from_user.id, db, bot)
    await send_with_banner(message, text, markup)


async def send_with_banner(message: Message, text: str, markup: InlineKeyboardMarkup) -> None:
    global _banner_id
    if not BANNER.exists():
        await message.answer(text, reply_markup=markup)
        return
    sent = await message.answer_photo(
        _banner_id or FSInputFile(BANNER), caption=text, reply_markup=markup
    )
    if sent.photo:
        _banner_id = sent.photo[-1].file_id


@router.message(Command("settings"))
async def cmd_settings(message: Message, db: Database, bot: Bot) -> None:
    text, markup = await render("settings", message.from_user.id, db, bot)
    await message.answer(text, reply_markup=markup)


@router.message(Command("help"))
async def cmd_help(message: Message, db: Database, bot: Bot) -> None:
    text, markup = await render("howto", message.from_user.id, db, bot)
    await message.answer(text, reply_markup=markup)


async def _show(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        if cb.message.photo:
            await cb.message.edit_caption(caption=text, reply_markup=markup)
        else:
            await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:  # "message is not modified"
        pass
    await cb.answer()


@router.callback_query(F.data.startswith("nav:"))
async def cb_nav(cb: CallbackQuery, db: Database, bot: Bot) -> None:
    await _show(cb, *await render(cb.data[4:], cb.from_user.id, db, bot))


@router.callback_query(F.data.startswith("t:"))
async def cb_toggle(cb: CallbackQuery, db: Database, bot: Bot) -> None:
    await db.toggle_setting(cb.from_user.id, cb.data[2:])
    await _show(cb, *await render("settings", cb.from_user.id, db, bot))


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, config: Config) -> None:
    if message.from_user.id not in config.admin_ids:
        return
    st = await db.stats()
    await message.answer(
        "<b>Статистика</b>\n\n"
        f"Пользователей: {st['users']}\n"
        f"Подключено: {st['connected']}\n"
        f"Сообщений в кэше: {st['messages']}"
    )


@router.message()
async def fallback(message: Message, db: Database, bot: Bot) -> None:
    """На любой другой текст — просто показываем меню."""
    await cmd_start(message, db, bot)
