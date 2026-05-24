from __future__ import annotations

import asyncio
import logging
import sys

from sqlalchemy import select
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bridge.config import load_settings
from bridge.database import init_db
from bridge.handlers.admin import handle_admin_message
from bridge.handlers.customer import (
    cmd_start,
    cmd_stats,
    cmd_status,
    handle_customer_media,
    handle_customer_text,
)
from bridge.models import Conversation
from bridge.database import get_session
from bridge.services.sla import sla_status

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("bridge")


async def sla_watchdog(context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = context.application.bot_data["settings"]
    with get_session() as session:
        convs = session.scalars(
            select(Conversation).where(Conversation.status == "open")
        ).all()
        for conv in convs:
            if conv.topic_id is None:
                continue
            st = sla_status(conv, settings.sla_first_response_minutes)
            if not st["breached"]:
                continue
            key = f"sla_alert_{conv.id}"
            if context.application.bot_data.get(key):
                continue
            context.application.bot_data[key] = True
            try:
                await context.bot.send_message(
                    chat_id=settings.admin_group_id,
                    message_thread_id=conv.topic_id,
                    text=(
                        f"⏰ **SLA 首响超时**\n"
                        f"已等待 {st['elapsed_minutes']} 分钟（阈值 {settings.sla_first_response_minutes} 分钟）\n"
                        f"请尽快回复客户。"
                    ),
                )
            except Exception:
                log.exception("SLA alert failed conv=%s", conv.id)


def build_app() -> Application:
    settings = load_settings()
    if not settings.bot_token:
        log.error("请配置 BOT_TOKEN")
        sys.exit(1)
    if not settings.admin_group_id:
        log.error("请配置 ADMIN_GROUP_ID")
        sys.exit(1)

    init_db(settings.database_url)

    app = (
        Application.builder()
        .token(settings.bot_token)
        .build()
    )
    app.bot_data["settings"] = settings

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("stats", cmd_stats))

    # 客户私聊
    private = filters.ChatType.PRIVATE
    app.add_handler(MessageHandler(private & filters.TEXT & ~filters.COMMAND, handle_customer_text))
    app.add_handler(
        MessageHandler(
            private & (filters.PHOTO | filters.Document.ALL | filters.VIDEO) & ~filters.COMMAND,
            handle_customer_media,
        )
    )

    # 管理群话题内回复
    admin_group = filters.Chat(settings.admin_group_id)
    app.add_handler(
        MessageHandler(
            admin_group & filters.TEXT & ~filters.COMMAND,
            handle_admin_message,
        )
    )
    app.add_handler(
        MessageHandler(
            admin_group & filters.COMMAND,
            handle_admin_message,
        )
    )
    app.add_handler(
        MessageHandler(
            admin_group & (filters.PHOTO | filters.Document.ALL | filters.VIDEO),
            handle_admin_message,
        )
    )

    if app.job_queue:
        app.job_queue.run_repeating(sla_watchdog, interval=120, first=30)

    return app


def main() -> None:
    # Python 3.14+ 不再自动创建事件循环
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    app = build_app()
    log.info("TeleBridge 启动中…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
