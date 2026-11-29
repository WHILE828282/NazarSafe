"""Доступ: пробный период, оплаченная подписка, «навсегда», админы."""
import time
from dataclasses import dataclass

from .config import Config
from .db import Database

DAY = 86400
FOREVER = -1

# тариф -> (название, дней; None = навсегда)
PLANS: dict[str, tuple[str, int | None]] = {
    "month": ("Месяц", 30),
    "quarter": ("3 месяца", 90),
    "forever": ("Навсегда", None),
}


@dataclass
class Access:
    kind: str          # admin | forever | paid | trial | expired
    until: int | None  # до какого времени действует (для paid/trial)

    @property
    def active(self) -> bool:
        return self.kind != "expired"


async def get_access(db: Database, config: Config, user_id: int) -> Access:
    if user_id in config.admin_ids:
        return Access("admin", None)
    created_at, paid_until, _ = await db.get_access_row(user_id)
    now = int(time.time())
    if paid_until == FOREVER:
        return Access("forever", None)
    if paid_until > now:
        return Access("paid", paid_until)
    trial_end = created_at + config.trial_days * DAY
    if trial_end > now and paid_until == 0:
        return Access("trial", trial_end)
    return Access("expired", None)


def available_plans(config: Config) -> list[tuple[str, str, int]]:
    """[(код, название, цена)] — только включённые тарифы."""
    return [(code, name, config.prices[code]) for code, (name, _) in PLANS.items()
            if config.prices.get(code, 0) > 0]


async def apply_plan(db: Database, user_id: int, plan: str) -> int:
    """Продлевает доступ. Возвращает новое значение paid_until."""
    _, paid_until, _ = await db.get_access_row(user_id)
    days = PLANS[plan][1]
    if days is None or paid_until == FOREVER:
        new = FOREVER
    else:
        start = max(int(time.time()), paid_until)
        new = start + days * DAY
    await db.set_paid_until(user_id, new)
    return new


async def revoke_plan(db: Database, user_id: int, plan: str) -> None:
    """Откатывает тариф при возврате звёзд."""
    _, paid_until, _ = await db.get_access_row(user_id)
    days = PLANS[plan][1]
    if days is None or paid_until == FOREVER:
        new = int(time.time()) - 1
    else:
        new = max(int(time.time()) - 1, paid_until - days * DAY)
    await db.set_paid_until(user_id, new)
