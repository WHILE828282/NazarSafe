"""Оплата звёздами Telegram (XTR): счёт, pre-checkout, успешный платёж, возврат."""
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from .. import texts as t
from ..access import PLANS, apply_plan, revoke_plan
from ..config import Config
from ..db import Database

router = Router(name="payments")
log = logging.getLogger(__name__)


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(cb: CallbackQuery, bot: Bot, config: Config) -> None:
    plan = cb.data[4:]
    price = config.prices.get(plan, 0)
    if plan not in PLANS or price <= 0:
        await cb.answer("Этот тариф недоступен", show_alert=True)
        return
    me = await bot.me()
    name = PLANS[plan][0]
    await bot.send_invoice(
        chat_id=cb.from_user.id,
        title=f"{me.first_name} — {name.lower()}",
        description=t.invoice_description(plan),
        payload=f"plan:{plan}",
        currency="XTR",
        prices=[LabeledPrice(label=name, amount=price)],
    )
    await cb.answer()


@router.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery, config: Config) -> None:
    plan = q.invoice_payload.removeprefix("plan:")
    if plan not in PLANS or q.currency != "XTR" or q.total_amount != config.prices.get(plan):
        await q.answer(ok=False, error_message="Цена изменилась — откройте меню и попробуйте ещё раз.")
        return
    await q.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(message: Message, db: Database) -> None:
    sp = message.successful_payment
    plan = sp.invoice_payload.removeprefix("plan:")
    await db.add_payment(sp.telegram_payment_charge_id, message.from_user.id, plan, sp.total_amount)
    paid_until = await apply_plan(db, message.from_user.id, plan)
    log.info("Оплата: user=%s plan=%s stars=%s", message.from_user.id, plan, sp.total_amount)
    await message.answer(t.paid(paid_until))


@router.message(Command("paysupport"))
async def cmd_paysupport(message: Message, config: Config) -> None:
    contact = config.support or (
        f'<a href="tg://user?id={next(iter(config.admin_ids))}">администратору</a>'
        if config.admin_ids else ""
    )
    await message.answer(t.paysupport(contact))


@router.message(Command("refund"))
async def cmd_refund(message: Message, command: CommandObject, bot: Bot, db: Database, config: Config) -> None:
    """/refund <charge_id> — вернуть звёзды (только для админов)."""
    if message.from_user.id not in config.admin_ids:
        return
    charge_id = (command.args or "").strip()
    payment = await db.get_payment(charge_id) if charge_id else None
    if not payment:
        await message.answer("Использование: <code>/refund ID_платежа</code>\nID есть в /payments.")
        return
    if payment["refunded"]:
        await message.answer("Этот платёж уже возвращён.")
        return
    try:
        await bot.refund_star_payment(user_id=payment["user_id"], telegram_payment_charge_id=charge_id)
    except Exception as e:
        await message.answer(f"Telegram не принял возврат: <code>{t.esc(str(e))}</code>")
        return
    await db.mark_refunded(charge_id)
    await revoke_plan(db, payment["user_id"], payment["plan"])
    await message.answer(f"Вернул {payment['amount']} ⭐ пользователю <code>{payment['user_id']}</code>.")


@router.message(Command("payments"))
async def cmd_payments(message: Message, db: Database, config: Config) -> None:
    """Последние платежи (только для админов)."""
    if message.from_user.id not in config.admin_ids:
        return
    async with db.conn.execute(
        "SELECT * FROM payments ORDER BY created_at DESC LIMIT 15"
    ) as cur:
        rows = await cur.fetchall()
    if not rows:
        await message.answer("Платежей пока нет.")
        return
    lines = [
        f"{t.when(r['created_at'])} · <code>{r['user_id']}</code> · {PLANS.get(r['plan'], (r['plan'],))[0]} · "
        f"{r['amount']} ⭐{' · возврат' if r['refunded'] else ''}\n<code>{r['charge_id']}</code>"
        for r in rows
    ]
    await message.answer("<b>Последние платежи</b>\n\n" + "\n\n".join(lines))
