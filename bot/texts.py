"""Все тексты бота в одном месте. Формат — HTML."""
import html
import os
from datetime import datetime
from zoneinfo import ZoneInfo

# Часовой пояс для времени в уведомлениях (все пользователи — по Москве)
TZ = ZoneInfo(os.getenv("TIMEZONE", "Europe/Moscow"))


def _now() -> datetime:
    return datetime.now(TZ)


def _dt(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, TZ)

DESCRIPTION = (
    "Показывает сообщения, которые собеседник удалил или изменил, "
    "и сохраняет фото, видео и голосовые с таймером.\n\n"
    "Подключается за полминуты: Настройки → Автоматизация чатов."
)
SHORT_DESCRIPTION = "Удалённые и изменённые сообщения — в одном месте."


def date(ts: int) -> str:
    return local_time(ts, "d")


def access_line(kind: str, until: int | None) -> str:
    if kind == "trial":
        left = max(1, round((until - _now().timestamp()) / 86400))
        return f"Пробный период — {left} {plural(left, 'день', 'дня', 'дней')}."
    if kind == "paid":
        return f"Подписка до {date(until)}."
    if kind == "forever":
        return "Доступ навсегда."
    if kind == "expired":
        return "<b>Доступ закончился</b> — уведомления на паузе."
    return ""


def home(connected: bool, access: str = "") -> str:
    if connected:
        text = (
            "<b>Всё работает.</b> Если собеседник удалит или изменит сообщение, "
            "оно появится здесь."
        )
    else:
        text = (
            "Сохраняю то, что от вас пытаются скрыть: удалённые сообщения, "
            "правки, фото и голосовые с таймером.\n\n"
            "Бот пока не подключён — это займёт полминуты."
        )
    if not access:
        return text
    return f"{text}\n\n{access if '<b>' in access else f'<i>{access}</i>'}"


def plans(access: str) -> str:
    return (
        "<b>Подписка</b>\n\n"
        "Удалённые, изменённые и исчезающие сообщения — без ограничений.\n"
        "Оплата звёздами Telegram, прямо в чате.\n\n"
        f"{access}"
    ).strip()


def invoice_description(plan: str) -> str:
    return {
        "month": "Доступ ко всем функциям на 30 дней.",
        "quarter": "Доступ ко всем функциям на 90 дней.",
        "year": "Доступ ко всем функциям на 365 дней.",
    }.get(plan, "Доступ ко всем функциям.")


def paid(paid_until: int) -> str:
    if paid_until == -1:
        return "<b>Оплачено</b>\n\nДоступ открыт навсегда. Спасибо!"
    return f"<b>Оплачено</b>\n\nПодписка действует до {date(paid_until)}. Спасибо!"


def paysupport(contact: str) -> str:
    text = "<b>Вопросы по оплате</b>\n\n"
    if contact:
        text += f"Напишите {contact} — разберёмся и, если нужно, вернём звёзды."
    else:
        text += "Опишите проблему ответом на это сообщение — мы разберёмся."
    return text


EXPIRED = (
    "<b>Доступ закончился</b>\n\n"
    "Сообщения по-прежнему сохраняются, но уведомления на паузе. "
    "Продлите подписку — и всё снова заработает."
)


def howto(username: str) -> str:
    return (
        "<b>Подключение</b>\n\n"
        "1. Откройте Настройки → <b>Изменить профиль</b>\n"
        "2. Внизу выберите <b>Автоматизация чатов</b>\n"
        f"3. Введите <code>@{username}</code> и нажмите «Добавить»\n\n"
        "<i>Premium не нужен. Бот видит только сообщения, "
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
    "Чтобы подключить снова: Настройки → Автоматизация чатов."
)
TIMED_FAILED = "Не получилось сохранить — возможно, сообщение уже исчезло."


# --- уведомления ---

def esc(s: str | None) -> str:
    return html.escape(s or "")


def who(name: str | None, user_id: int | None) -> str:
    name = esc(name) or "Собеседник"
    return f'<a href="tg://user?id={user_id}">{name}</a>' if user_id else name


def local_time(ts: int, fmt: str) -> str:
    """Время, которое Telegram покажет в часовом поясе устройства читателя.
    fmt: t — 14:05, d — 29.11.2026, dt — дата и время.
    Внутри тега — запасной текст (по TIMEZONE) для старых версий Telegram."""
    fallback = {"t": "%H:%M", "d": "%d.%m.%Y", "dt": "%d.%m, %H:%M"}[fmt]
    return f'<tg-time unix="{int(ts)}" format="{fmt}">{_dt(ts).strftime(fallback)}</tg-time>'


def when(ts: int) -> str:
    # если сообщение старше суток — показываем и дату
    return local_time(ts, "t" if _now().timestamp() - ts < 20 * 3600 else "dt")


def now_hm() -> str:
    return local_time(int(_now().timestamp()), "t")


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


# --- выдача безлимита по коду ---
GRANT_ASK = (
    "<b>Код принят</b>\n\n"
    "Пришлите ID человека или перешлите любое его сообщение — выдам безлимит.\n"
    "<i>Чтобы забрать безлимит, пришлите ID с минусом: -123456789</i>"
)
GRANT_BAD_ID = "Не похоже на ID — нужны только цифры, например <code>123456789</code>."
GRANT_NOTIFY = "<b>Вам открыт безлимитный доступ</b>\n\nВсе функции бота — без ограничений и без оплаты."
GRANT_NOT_NOTIFIED = (
    "<i>Уведомить человека не получилось — он ещё не запускал бота. "
    "Доступ уже выдан, он увидит его после /start.</i>"
)


def grant_done(user_id: int) -> str:
    return f"Готово — у <code>{user_id}</code> безлимит."


def grant_revoked(user_id: int) -> str:
    return f"Безлимит у <code>{user_id}</code> снят."
