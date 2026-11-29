"""Все тексты бота в одном месте. Формат — HTML."""
import html
from datetime import datetime

DESCRIPTION = (
    "Показывает сообщения, которые собеседник удалил или изменил, "
    "и сохраняет фото, видео и голосовые с таймером.\n\n"
    "Работает через Telegram Business — нужен Premium."
)
SHORT_DESCRIPTION = "Удалённые и изменённые сообщения — в одном месте."


def home(connected: bool) -> str:
    if connected:
        return (
            "<b>Всё работает.</b> Если собеседник удалит или изменит сообщение, "
            "оно появится здесь."
        )
    return (
        "Сохраняю то, что от вас пытаются скрыть: удалённые сообщения, "
        "правки, фото и голосовые с таймером.\n\n"
        "Бот пока не подключён — это займёт полминуты."
    )


def howto(username: str) -> str:
    return (
        "<b>Подключение</b>\n\n"
        "1. Настройки → Telegram Business\n"
        f"2. Чат-боты → <code>@{username}</code>\n"
        "3. Выберите, к каким чатам дать доступ\n\n"
        "<i>Нужен Telegram Premium. Бот видит только сообщения, "
        "пришедшие после подключения.</i>"
    )


ABOUT = (
    "<b>Как это работает</b>\n\n"
    "<b>Удалённые.</b> Пришлю текст или файл, который собеседник удалил.\n\n"
    "<b>Изменённые.</b> Покажу, как сообщение выглядело до правки.\n\n"
    "<b>С таймером.</b> Такие фото, видео, голосовые и кружки не доходят "
    "до ботов сами. Ответьте на сообщение любым текстом — и я сохраню его сюда.\n\n"
    "<i>Ваши собственные сообщения не отслеживаются.</i>"
)

SETTINGS = "<b>Уведомления</b>\n\nО чём сообщать:"

CONNECTED = (
    "<b>Бот подключён</b>\n\n"
    "Удалённые и изменённые сообщения будут приходить сюда."
)
DISCONNECTED = (
    "<b>Бот отключён</b>\n\n"
    "Чтобы подключить снова: Настройки → Telegram Business → Чат-боты."
)
TIMED_FAILED = "Не получилось сохранить — возможно, сообщение уже исчезло."


# --- уведомления ---

def esc(s: str | None) -> str:
    return html.escape(s or "")


def who(name: str | None, user_id: int | None) -> str:
    name = esc(name) or "Собеседник"
    return f'<a href="tg://user?id={user_id}">{name}</a>' if user_id else name


def when(ts: int) -> str:
    dt = datetime.fromtimestamp(ts)
    if dt.date() == datetime.now().date():
        return dt.strftime("%H:%M")
    return dt.strftime("%d.%m, %H:%M")


def now_hm() -> str:
    return datetime.now().strftime("%H:%M")


def label(media_label: str | None) -> str:
    return f"<i>{media_label}</i>" if media_label else ""


def body(text: str | None, media_label: str | None = None) -> str:
    """Содержимое сообщения: подпись медиа + текст."""
    parts = [p for p in (label(media_label), esc(text)) if p]
    return "\n".join(parts) or "<i>пустое сообщение</i>"


def quote(text: str | None, media_label: str | None = None) -> str:
    """Текст сообщения обычным шрифтом, отдельным абзацем (без цитаты —
    в Telegram цитаты рендерятся мелко)."""
    return f"\n{body(text, media_label)}\n\n"


def plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def footer(sent_at: int, action: str) -> str:
    return f"<i>отправлено {when(sent_at)} · {action} {now_hm()}</i>"


# 🗑 Ильдар К · удалено
#
# текст сообщения
#
# отправлено 14:02 · удалено 14:05
def deleted(sender: str, quoted: str, sent_at: int) -> str:
    return f"🗑 <b>{sender}</b> · удалено\n{quoted}{footer(sent_at, 'удалено')}"


def deleted_caption(sender: str, text: str | None, sent_at: int) -> str:
    return deleted(sender, quote(text) if text else "\n", sent_at)


# 🗑 Ильдар К · удалено 3 сообщения
#
# 14:10 — первое
# 14:11 — второе
def deleted_bulk(sender: str, items: list[tuple[int, str | None, str | None]]) -> str:
    n = len(items)
    lines = "\n".join(f"<i>{when(ts)}</i> — {body(text, ml)}" for ts, text, ml in items)
    return (
        f"🗑 <b>{sender}</b> · удалено {n} {plural(n, 'сообщение', 'сообщения', 'сообщений')}\n\n"
        f"{lines}\n\n<i>удалено {now_hm()}</i>"
    )


# ✏️ Ильдар К · изменено
#
# Было: старый текст
# Стало: новый текст
def edited(sender: str, old: str, new: str, sent_at: int) -> str:
    return (
        f"✏️ <b>{sender}</b> · изменено\n\n"
        f"<b>Было:</b> {old.strip()}\n"
        f"<b>Стало:</b> {new.strip()}\n\n"
        f"{footer(sent_at, 'изменено')}"
    )


def timed(sender: str, title: str) -> str:
    return f"🔥 <b>{sender}</b> · {title.lower()}"
