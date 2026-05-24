from __future__ import annotations

import logging

from sqlalchemy import select
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bridge.config import Settings
from bridge.database import get_session
from bridge.models import Conversation, Customer, MessageLog, utcnow
from bridge.repository import get_conversation_by_topic, log_message
from bridge.services.summary import build_summary
from bridge.services.templates import resolve_template
from bridge.services.triage import topic_title
from bridge.utils import truncate

log = logging.getLogger(__name__)


def _is_admin_topic(update: Update, settings: Settings) -> bool:
    msg = update.message
    if msg is None or msg.chat_id != settings.admin_group_id:
        return False
    return msg.message_thread_id is not None and msg.is_topic_message


def _admin_ok(update: Update, settings: Settings) -> bool:
    user = update.effective_user
    return user is not None and user.id in settings.admin_user_ids


async def handle_admin_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.application.bot_data["settings"]
    if not _is_admin_topic(update, settings) or not _admin_ok(update, settings):
        return
    msg = update.message
    if msg is None or msg.message_thread_id is None:
        return

    text = (msg.text or msg.caption or "").strip()
    if not text:
        return

    # 话题内命令
    if text.startswith("/"):
        await _admin_command(update, context, text)
        return

    # 快捷模板 !name
    if text.startswith("!"):
        tpl = resolve_template(settings, text[1:].split()[0])
        if tpl:
            text = tpl
        else:
            await msg.reply_text(f"未知模板 `{text[1:]}`，请在 config.yaml 的 templates 中配置。")
            return

    with get_session() as session:
        conv = get_conversation_by_topic(session, msg.message_thread_id)
        if conv is None:
            await msg.reply_text("未找到对应客户会话。")
            return
        customer = session.get(Customer, conv.customer_id)
        if customer is None or customer.is_banned:
            await msg.reply_text("客户不存在或已被封禁。")
            return

        if conv.first_response_at is None:
            conv.first_response_at = utcnow()

        log_message(
            session,
            conv,
            direction="out",
            body=text,
            telegram_message_id=msg.message_id,
            admin_user_id=update.effective_user.id if update.effective_user else None,
        )

    try:
        if msg.photo or msg.document or msg.video:
            await msg.copy(chat_id=customer.user_id, caption=text)
        else:
            await context.bot.send_message(chat_id=customer.user_id, text=text)
    except Exception as e:
        log.exception("发送给客户失败")
        await msg.reply_text(f"发送失败: {e}")


async def _admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    settings: Settings = context.application.bot_data["settings"]
    msg = update.message
    if msg is None or msg.message_thread_id is None:
        return

    parts = text.split(maxsplit=1)
    cmd = parts[0].lower().split("@")[0]
    arg = parts[1] if len(parts) > 1 else ""

    with get_session() as session:
        conv = get_conversation_by_topic(session, msg.message_thread_id)
        if conv is None and cmd not in {"/search", "/stats"}:
            await msg.reply_text("未找到会话。")
            return
        customer = session.get(Customer, conv.customer_id) if conv else None

        if cmd == "/note":
            if not arg:
                await msg.reply_text("用法: /note 内部备注（客户不可见）")
                return
            log_message(session, conv, direction="note", body=arg, admin_user_id=update.effective_user.id)
            await msg.reply_text("✅ 已记录内部备注。")
            return

        if cmd == "/close":
            conv.status = "closed"
            conv.closed_at = utcnow()
            logs = session.scalars(
                select(MessageLog).where(MessageLog.conversation_id == conv.id).order_by(MessageLog.id)
            ).all()
            summary = build_summary(conv, list(logs))
            await msg.reply_text(summary)
            if conv.topic_id:
                try:
                    await context.bot.close_forum_topic(settings.admin_group_id, conv.topic_id)
                except Exception:
                    pass
            return

        if cmd == "/open":
            conv.status = "open"
            conv.closed_at = None
            if conv.topic_id:
                try:
                    await context.bot.reopen_forum_topic(settings.admin_group_id, conv.topic_id)
                except Exception:
                    pass
            if customer:
                await context.bot.send_message(chat_id=customer.user_id, text="客服已重新开启会话，请继续留言。")
            await msg.reply_text("会话已重新打开。")
            return

        if cmd == "/ban":
            if customer:
                customer.is_banned = True
            conv.status = "closed"
            await msg.reply_text("客户已封禁。")
            return

        if cmd == "/vip":
            if customer:
                customer.is_vip = True
            await msg.reply_text("已标记 VIP。")
            return

        if cmd == "/priority":
            level = arg.lower() or "normal"
            if level not in {"high", "normal", "low"}:
                await msg.reply_text("用法: /priority high|normal|low")
                return
            conv.priority = level
            if customer and conv.topic_id:
                title = topic_title(
                    customer.display_name or str(customer.user_id),
                    customer.user_id,
                    conv.priority,
                    conv.category,
                    conv.status,
                )
                try:
                    await context.bot.edit_forum_topic(
                        settings.admin_group_id, conv.topic_id, name=title[:128]
                    )
                except Exception:
                    pass
            await msg.reply_text(f"优先级已设为 {level}。")
            return

        if cmd == "/profile":
            if customer is None:
                return
            logs = session.scalars(
                select(MessageLog).where(MessageLog.conversation_id == conv.id).order_by(MessageLog.id)
            ).all()
            await msg.reply_text(
                truncate(
                    f"👤 客户档案\n"
                    f"ID: `{customer.user_id}`\n"
                    f"用户名: @{customer.username or '无'}\n"
                    f"VIP: {customer.is_vip} | 封禁: {customer.is_banned}\n"
                    f"会话 #{conv.id} | {conv.category} | {conv.priority}\n\n"
                    + build_summary(conv, list(logs))
                ),
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        if cmd == "/search":
            keyword = arg.strip()
            if len(keyword) < 2:
                await msg.reply_text("用法: /search 关键词（至少 2 字）")
                return
            stmt = (
                select(MessageLog)
                .where(MessageLog.body.contains(keyword))
                .order_by(MessageLog.id.desc())
                .limit(8)
            )
            rows = session.scalars(stmt).all()
            if not rows:
                await msg.reply_text("未找到匹配记录。")
                return
            lines = [f"🔍 搜索 `{keyword}`:"]
            for r in rows:
                lines.append(f"- [{r.direction}] {r.body[:80]}…")
            await msg.reply_text(truncate("\n".join(lines)))
            return

    await msg.reply_text("未知命令。可用: /note /close /open /ban /vip /priority /profile /search")
