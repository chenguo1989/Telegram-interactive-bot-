from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from bridge.models import Conversation, MessageLog


def is_business_hours(hours: str | None, tz_name: str) -> bool:
    if not hours or "-" not in hours:
        return True
    start_s, end_s = hours.split("-", 1)
    tz = ZoneInfo(tz_name)
    now = datetime.now(tz).time()
    sh, sm = map(int, start_s.strip().split(":"))
    eh, em = map(int, end_s.strip().split(":"))
    start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
    end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
    cur = now.replace(tzinfo=None)
    return start <= cur <= end


def build_summary(conv: Conversation, logs: list[MessageLog]) -> str:
    inbound = [m for m in logs if m.direction == "in"]
    outbound = [m for m in logs if m.direction == "out"]
    notes = [m for m in logs if m.direction == "note"]
    lines = [
        "📋 **会话摘要**",
        f"- 分类: `{conv.category}` | 优先级: `{conv.priority}` | 情绪: `{conv.sentiment or 'neutral'}`",
        f"- 消息: 客户 {len(inbound)} / 客服 {len(outbound)} / 内部备注 {len(notes)}",
    ]
    if inbound:
        preview = inbound[0].body[:120].replace("\n", " ")
        lines.append(f"- 首条客户消息: {preview}…")
    if outbound:
        preview = outbound[-1].body[:120].replace("\n", " ")
        lines.append(f"- 最后客服回复: {preview}…")
    return "\n".join(lines)
