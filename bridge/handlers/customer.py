from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bridge.database import get_session
from bridge.models import Conversation, Customer, utcnow
from bridge.repository import (
    get_open_conversation,
    get_or_create_customer,
    log_message,
    rate_limit_ok,
)
from bridge.services.captcha import issue_captcha, process_captcha_answer
from bridge.services.redaction import redact_text
from bridge.services.sla import format_sla_line
from bridge.services.summary import is_business_hours
from bridge.services.triage import topic_title, triage_message
from bridge.utils import truncate

if TYPE_CHECKING:
    from bridge.config import Settings

log = logging.getLogger(__name__)


async def _ensure_captcha_or_reply(
    update: Update,
    settings: Settings,
    text: str | None = None,
) -> bool:
    """
    若用户尚未通过验证，处理验证流程并返回 True（调用方应停止后续逻辑）。
    text 为 None 时仅下发题目（如 /start）。
    """
    if not settings.enable_captcha:
        return False

    user = update.effective_user
    if user is None or update.message is None:
        return True

    with get_session() as session:
        customer = get_or_create_customer(session, user)
        if customer.is_banned:
            await update.message.reply_text("您已被限制使用客服，如有疑问请联系管理员。")
            return True

        if customer.captcha_passed:
            return False

        if text is None:
            if customer.captcha_answer is None:
                question = issue_captcha(customer)
            else:
                question = "请继续完成人机验证，回复上方数学题的数字答案。"
            await update.message.reply_text(question)
            return True

        result, reply = process_captcha_answer(session, customer, text)
        if result == "passed":
            await update.message.reply_text(
                f"{settings.welcome_message}\n\n✅ 验证通过，请发送您要咨询的内容。"
            )
            return True
        if reply:
            await update.message.reply_text(reply)
        return True


async def ensure_topic(
    context: ContextTypes.DEFAULT_TYPE,
    settings: Settings,
    conv: Conversation,
    customer: Customer,
) -> int:
    if conv.topic_id:
        return conv.topic_id
    title = topic_title(
        customer.display_name or str(customer.user_id),
        customer.user_id,
        conv.priority,
        conv.category,
        conv.status,
    )
    topic = await context.bot.create_forum_topic(
        chat_id=settings.admin_group_id,
        name=title[:128],
    )
    conv.topic_id = topic.message_thread_id
    card = (
        f"🆕 **新客户会话**\n"
        f"- 用户: {customer.display_name} (@{customer.username or '无'}) `{customer.user_id}`\n"
        f"- 分类: `{conv.category}` | 优先级: `{conv.priority}` | 情绪: `{conv.sentiment}`\n"
        f"- VIP: {'是' if customer.is_vip else '否'}\n\n"
        f"回复本话题即可与客户对话。\n"
        f"内部备注: `/note 内容`（客户不可见）\n"
        f"快捷模板: `!greeting` 等\n"
        f"关单: `/close`"
    )
    await context.bot.send_message(
        chat_id=settings.admin_group_id,
        message_thread_id=conv.topic_id,
        text=card,
        parse_mode=ParseMode.MARKDOWN,
    )
    return conv.topic_id


async def forward_customer_to_admin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    settings: Settings,
    text: str,
    *,
    media_message=None,
) -> None:
    user = update.effective_user
    if user is None or update.message is None:
        return

    with get_session() as session:
        customer = get_or_create_customer(session, user)
        if customer.is_banned:
            await update.message.reply_text("您已被限制使用客服，如有疑问请联系管理员。")
            return

        if not rate_limit_ok(customer, settings.message_interval):
            await update.message.reply_text("发送太频繁，请稍后再试。")
            return

        conv = get_open_conversation(session, customer.user_id)
        if conv is None or conv.status == "closed":
            triage = triage_message(text, settings.triage_rules, customer.is_vip)
            conv = Conversation(
                customer_id=customer.user_id,
                priority=triage.priority,
                category=triage.category,
                sentiment=triage.sentiment,
            )
            session.add(conv)
            session.flush()
        else:
            triage = triage_message(text, settings.triage_rules, customer.is_vip)
            if triage.priority == "high":
                conv.priority = "high"
            conv.sentiment = triage.sentiment

        customer.last_message_at = utcnow()
        safe_text, redacted = redact_text(text, settings.redaction_patterns)
        log_message(session, conv, direction="in", body=safe_text, telegram_message_id=update.message.message_id)

        topic_id = await ensure_topic(context, settings, conv, customer)

        header = ""
        if triage.alert:
            header = "🚨 **高优先级提醒**\n"
        if redacted:
            header += f"🔒 已脱敏: {', '.join(redacted)}\n"
        header += format_sla_line(conv, settings.sla_first_response_minutes) + "\n\n"

        if media_message is not None:
            await media_message.copy(
                chat_id=settings.admin_group_id,
                message_thread_id=topic_id,
                caption=f"{header}{safe_text}" if safe_text else header,
            )
        else:
            await context.bot.send_message(
                chat_id=settings.admin_group_id,
                message_thread_id=topic_id,
                text=truncate(header + safe_text),
            )

        if not is_business_hours(settings.business_hours, settings.timezone):
            if conv.message_count <= 1:
                await update.message.reply_text(settings.after_hours_message)


async def handle_customer_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if update.message is None or not update.message.text:
        return
    text = update.message.text.strip()

    # 人机验证
    if await _ensure_captcha_or_reply(update, settings, text):
        return

    await forward_customer_to_admin(update, context, settings, text)


async def handle_customer_media(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if update.message is None:
        return

    if await _ensure_captcha_or_reply(update, settings):
        return

    caption = update.message.caption or "[媒体消息]"
    await forward_customer_to_admin(update, context, settings, caption, media_message=update.message)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if await _ensure_captcha_or_reply(update, settings):
        return
    await update.effective_chat.send_message(settings.welcome_message)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    user = update.effective_user
    if user is None:
        return
    with get_session() as session:
        customer = get_or_create_customer(session, user)
        if settings.enable_captcha and not customer.captcha_passed:
            await update.message.reply_text("请先发送 /start 完成人机验证。")
            return
        conv = get_open_conversation(session, user.id)
        if conv is None:
            await update.message.reply_text("当前没有进行中的会话，直接留言即可创建。")
            return
        sla = format_sla_line(conv, context.application.bot_data["settings"].sla_first_response_minutes)
        await update.message.reply_text(
            f"会话状态: {conv.status}\n分类: {conv.category}\n优先级: {conv.priority}\n{sla}"
        )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if update.effective_user.id not in settings.admin_user_ids:
        return
    with get_session() as session:
        open_count = session.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.status == "open")
        )
        closed = session.scalar(
            select(func.count()).select_from(Conversation).where(Conversation.status == "closed")
        )
    await update.message.reply_text(
        f"📊 统计\n进行中: {open_count}\n已关闭: {closed}"
    )
