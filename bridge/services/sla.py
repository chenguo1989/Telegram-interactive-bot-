from __future__ import annotations

from datetime import datetime, timezone

from bridge.models import Conversation


def minutes_since(dt: datetime | None) -> float | None:
    if dt is None:
        return None
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (now - dt).total_seconds() / 60.0


def sla_status(conv: Conversation, sla_minutes: int) -> dict[str, str | float | bool]:
    waiting = conv.first_response_at is None and conv.status == "open"
    elapsed = minutes_since(conv.created_at) or 0.0
    breached = waiting and elapsed > sla_minutes
    remaining = max(0.0, sla_minutes - elapsed) if waiting else 0.0
    return {
        "waiting_first_response": waiting,
        "elapsed_minutes": round(elapsed, 1),
        "remaining_minutes": round(remaining, 1),
        "breached": breached,
    }


def format_sla_line(conv: Conversation, sla_minutes: int) -> str:
    s = sla_status(conv, sla_minutes)
    if not s["waiting_first_response"]:
        if conv.first_response_at:
            fr = minutes_since(conv.created_at)
            return f"SLA: 首响已达成（约 {fr:.0f} 分钟内）"
        return "SLA: 会话已关闭"
    if s["breached"]:
        return f"⚠️ SLA 超时！已等待 {s['elapsed_minutes']} 分钟（阈值 {sla_minutes} 分钟）"
    return f"SLA: 剩余 {s['remaining_minutes']} 分钟（阈值 {sla_minutes} 分钟）"
