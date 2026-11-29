"""Личка с ботом: одно сообщение-меню, по которому переходят кнопками."""
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from pathlib import Path

from aiogram.types import (
    CallbackQuery, FSInputFile, InlineKeyboardButton as Btn, InlineKeyboardMarkup, Message,
)

from .. import texts as t
from ..access import PLANS, available_plans, get_access
from ..config import Config
from ..db import Database, UserSettings

router = Router(name="user")

BANNER = Path(__file__).resolve().parents[2] / "assets" / "banner.png"
_banner_id: str | None = None  # после первой отправки шлём по file_id
router.message.filter(F.chat.type == "private")


def kb(*rows: list[Btn]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=list(rows))


BACK = [Btn(text="← Назад", callback_data="nav:home")]
# открывает настройки Telegram, там пункт «Автоматизация чатов»
PROFILE_URL = "tg://settings"
PROFILE_BTN = Btn(text="Подключить", url=PROFILE_URL)


def without_deeplinks(markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    """Убирает кнопки с tg://-ссылками — на случай, если клиент их не принял."""
    if not markup:
        return markup
    rows = [[b for b in row if not (b.url or "").startswith("tg://")] for row in markup.inline_keyboard]
    return InlineKeyboardMarkup(inline_keyboard=[r for r in rows if r])


SUB_BTN = Btn(text="Подписка ⭐", callback_data="nav:plans")


def support_url(contact: str) -> str | None:
    if contact.startswith("@"):
        return f"https://t.me/{contact[1:]}"
    if contact.startswith("https://"):
        return contact
    return None


def home_kb(connected: bool, show_sub: bool, support: str | None) -> InlineKeyboardMarkup:
    rows = []
    if connected:
        rows.append([Btn(text="Уведомления", callback_data="nav:settings"),
                     Btn(text="Как это работает", callback_data="nav:about")])
    else:
        rows.append([PROFILE_BTN, Btn(text="Как подключить", callback_data="nav:howto")])
        rows.append([Btn(text="Как это работает", callback_data="nav:about")])
    last = [SUB_BTN] if show_sub else []
    if support:
        last.append(Btn(text="Поддержка", url=support))
    if last:
        rows.append(last)
    return kb(*rows)


def plans_kb(config: Config) -> InlineKeyboardMarkup:
    month = config.prices.get("month", 0)
    rows = []
    for code, name, price in available_plans(config):
        label = f"{name} · {price} ⭐"
        days = PLANS[code][1]
        # показываем выгоду относительно помесячной оплаты
        if month and days and days > 30:
            full = month * round(days / 30)
            if full > price:
                label += f"  −{round((1 - price / full) * 100)}%"
        rows.append([Btn(text=label, callback_data=f"buy:{code}")])
    return kb(*rows, BACK)


def settings_kb(s: UserSettings) -> InlineKeyboardMarkup:
    def row(label: str, on: bool, field: str) -> list[Btn]:
        return [Btn(text=f"{label}  {'●' if on else '○'}", callback_data=f"t:{field}")]

    return kb(
        row("Удалённые", s.notify_deletes, "notify_deletes"),
        row("Изменённые", s.notify_edits, "notify_edits"),
        row("С таймером", s.save_timed, "save_timed"),
        BACK,
    )


async def render(
    page: str, user_id: int, db: Database, bot: Bot, config: Config
) -> tuple[str, InlineKeyboardMarkup]:
    if page == "howto":
        me = await bot.me()
        return t.howto(me.username), kb([PROFILE_BTN], BACK)
    if page == "about":
        return t.ABOUT, kb(BACK)
    if page == "settings":
        return t.SETTINGS, settings_kb(await db.get_settings(user_id))
    access = await get_access(db, config, user_id)
    line = t.access_line(access.kind, access.until)
    if page == "plans":
        return t.plans(line), plans_kb(config)
    connected = await db.is_connected(user_id)
    show_sub = access.kind != "admin" and bool(available_plans(config))
    return t.home(connected, line), home_kb(connected, show_sub, support_url(config.support))


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, bot: Bot, config: Config) -> None:
    await db.ensure_user(message.from_user.id)
    text, markup = await render("home", message.from_user.id, db, bot, config)
    await send_with_banner(message, text, markup)


async def send_with_banner(message: Message, text: str, markup: InlineKeyboardMarkup) -> None:
    global _banner_id
    if not BANNER.exists():
        await safe_answer(message, text, markup)
        return
    try:
        sent = await message.answer_photo(
            _banner_id or FSInputFile(BANNER), caption=text, reply_markup=markup
        )
    except TelegramBadRequest:
        sent = await message.answer_photo(
            _banner_id or FSInputFile(BANNER), caption=text, reply_markup=without_deeplinks(markup)
        )
    if sent.photo:
        _banner_id = sent.photo[-1].file_id


@router.message(Command("settings"))
async def cmd_settings(message: Message, db: Database, bot: Bot, config: Config) -> None:
    text, markup = await render("settings", message.from_user.id, db, bot, config)
    await safe_answer(message, text, markup)


@router.message(Command("help"))
async def cmd_help(message: Message, db: Database, bot: Bot, config: Config) -> None:
    text, markup = await render("howto", message.from_user.id, db, bot, config)
    await safe_answer(message, text, markup)


async def safe_answer(message: Message, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await message.answer(text, reply_markup=markup)
    except TelegramBadRequest:
        await message.answer(text, reply_markup=without_deeplinks(markup))


async def _edit(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None) -> None:
    if cb.message.photo:
        await cb.message.edit_caption(caption=text, reply_markup=markup)
    else:
        await cb.message.edit_text(text, reply_markup=markup)


async def _show(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await _edit(cb, text, markup)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            try:
                await _edit(cb, text, without_deeplinks(markup))
            except TelegramBadRequest:
                pass
    await cb.answer()


@router.callback_query(F.data.startswith("nav:"))
async def cb_nav(cb: CallbackQuery, db: Database, bot: Bot, config: Config) -> None:
    await _show(cb, *await render(cb.data[4:], cb.from_user.id, db, bot, config))


@router.callback_query(F.data.startswith("t:"))
async def cb_toggle(cb: CallbackQuery, db: Database, bot: Bot, config: Config) -> None:
    await db.toggle_setting(cb.from_user.id, cb.data[2:])
    await _show(cb, *await render("settings", cb.from_user.id, db, bot, config))


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, config: Config) -> None:
    if message.from_user.id not in config.admin_ids:
        return
    st = await db.stats()
    await message.answer(
        "<b>Статистика</b>\n\n"
        f"Пользователей: {st['users']}\n"
        f"Подключено: {st['connected']}\n"
        f"Сообщений в кэше: {st['messages']}\n"
        f"С подпиской: {st['paid']}\n"
        f"Заработано: {st['stars']} ⭐"
    )


LINK_CANDIDATES = [
    "tg://settings/edit",
    "tg://settings/my-profile/edit",
    "tg://settings/edit_profile",
    "tg://settings/profile",
    "tg://settings/edit/chat-automation",
    "tg://settings/chat-automation",
    "tg://settings/business",
    "tg://settings/business/chatbots",
]


@router.message(Command("linktest"))
async def cmd_linktest(message: Message, config: Config) -> None:
    """Админ: кнопки с вариантами ссылок, чтобы найти рабочую на своём клиенте."""
    if message.from_user.id not in config.admin_ids:
        return
    for i, url in enumerate(LINK_CANDIDATES, 1):
        try:
            await message.answer(
                f"<b>{i}.</b> <code>{url}</code>",
                reply_markup=kb([Btn(text=f"Вариант {i}", url=url)]),
            )
        except TelegramBadRequest as e:
            await message.answer(f"<b>{i}.</b> <code>{url}</code> — Telegram не принял: {t.esc(str(e))}")


@router.message(F.reply_markup)
async def inspect_buttons(message: Message, db: Database, bot: Bot, config: Config) -> None:
    """Админ пересылает сообщение с кнопками — показываем, что в них зашито."""
    if message.from_user.id not in config.admin_ids:
        await cmd_start(message, db, bot, config)
        return
    lines = []
    for row in message.reply_markup.inline_keyboard:
        for b in row:
            target = b.url or (b.web_app and b.web_app.url) or b.callback_data or (
                b.login_url and b.login_url.url) or b.switch_inline_query or "—"
            lines.append(f"<b>{t.esc(b.text)}</b>\n<code>{t.esc(str(target))}</code>")
    await message.answer("<b>Кнопки в сообщении</b>\n\n" + ("\n\n".join(lines) or "кнопок нет"))


@router.message()
async def fallback(message: Message, db: Database, bot: Bot, config: Config) -> None:
    """На любой другой текст — просто показываем меню."""
    await cmd_start(message, db, bot, config)
