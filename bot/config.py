import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    admin_ids: frozenset[int]
    retention_days: int
    trial_days: int
    prices: dict[str, int]  # тариф -> цена в звёздах (0 = тариф выключен)
    support: str            # контакт для /paysupport
    grant_code: str = ""    # секретный код для выдачи безлимита ("" — выключено)


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан (см. .env.example)")
    admins = frozenset(
        int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
    )
    return Config(
        bot_token=token,
        db_path=os.getenv("DB_PATH", "data/bot.db"),
        admin_ids=admins,
        retention_days=int(os.getenv("RETENTION_DAYS", "30")),
        trial_days=int(os.getenv("TRIAL_DAYS", "3")),
        prices={
            "month": int(os.getenv("PRICE_MONTH", "100")),
            "quarter": int(os.getenv("PRICE_QUARTER", "250")),
            "year": int(os.getenv("PRICE_YEAR", "900")),
        },
        support=os.getenv("SUPPORT_CONTACT", "@NagirovSvr").strip(),
        grant_code=os.getenv("GRANT_CODE", "").strip(),
    )
