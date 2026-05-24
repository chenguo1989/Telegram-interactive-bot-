from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from bridge.models import Conversation, Customer, MessageLog, utcnow


def get_or_create_customer(session: Session, user: object) -> Customer:
    uid = user.id
    c = session.get(Customer, uid)
    if c:
        c.username = getattr(user, "username", c.username)
        c.display_name = getattr(user, "full_name", c.display_name)
        return c
    c = Customer(
        user_id=uid,
        username=getattr(user, "username", None),
        display_name=getattr(user, "full_name", None),
    )
    session.add(c)
    session.flush()
    return c


def get_open_conversation(session: Session, customer_id: int) -> Conversation | None:
    stmt = (
        select(Conversation)
        .where(Conversation.customer_id == customer_id)
        .where(Conversation.status == "open")
        .order_by(Conversation.id.desc())
    )
    return session.scalars(stmt).first()


def get_conversation_by_topic(session: Session, topic_id: int) -> Conversation | None:
    stmt = select(Conversation).where(Conversation.topic_id == topic_id)
    return session.scalars(stmt).first()


def log_message(
    session: Session,
    conv: Conversation,
    *,
    direction: str,
    body: str,
    telegram_message_id: int | None = None,
    admin_user_id: int | None = None,
) -> MessageLog:
    row = MessageLog(
        conversation_id=conv.id,
        direction=direction,
        body=body,
        telegram_message_id=telegram_message_id,
        admin_user_id=admin_user_id,
    )
    conv.message_count += 1
    conv.updated_at = utcnow()
    session.add(row)
    session.flush()
    return row


def rate_limit_ok(customer: Customer, interval: float) -> bool:
    if interval <= 0 or customer.last_message_at is None:
        return True
    now = datetime.now(timezone.utc)
    last = customer.last_message_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return (now - last).total_seconds() >= interval
