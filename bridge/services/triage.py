from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass
class TriageResult:
    category: str = "general"
    priority: str = "normal"
    alert: bool = False
    sentiment: str = "neutral"
    tags: list[str] | None = None


NEGATIVE_WORDS = ["投诉", "愤怒", "垃圾", "骗子", "差评", "refund", "scam", "angry", "fuck"]
POSITIVE_WORDS = ["谢谢", "感谢", "great", "thanks", "good", "解决了"]


def analyze_sentiment(text: str) -> str:
    low = text.lower()
    neg = sum(1 for w in NEGATIVE_WORDS if w in low)
    pos = sum(1 for w in POSITIVE_WORDS if w in low)
    if neg >= 2 or ("!" in text and neg >= 1):
        return "angry"
    if neg > pos:
        return "negative"
    if pos > neg:
        return "positive"
    return "neutral"


def triage_message(text: str, rules: list[dict[str, Any]], is_vip: bool = False) -> TriageResult:
    low = text.lower()
    result = TriageResult(sentiment=analyze_sentiment(text), tags=[])

    for rule in rules:
        keywords = rule.get("keywords") or []
        if any(k.lower() in low for k in keywords):
            result.category = rule.get("category", result.category)
            result.priority = rule.get("priority", result.priority)
            result.alert = bool(rule.get("alert", False))
            result.tags = [result.category]
            break

    if result.sentiment == "angry" and result.priority != "high":
        result.priority = "high"
        result.alert = True
        result.tags = (result.tags or []) + ["emotion:angry"]

    if is_vip:
        if result.priority == "low":
            result.priority = "normal"
        result.tags = (result.tags or []) + ["vip"]

    return result


def topic_title(
    display_name: str,
    user_id: int,
    priority: str,
    category: str,
    status: str,
) -> str:
    icon = {"high": "🔴", "normal": "🟡", "low": "🟢"}.get(priority, "🟡")
    st = "✅" if status == "closed" else "💬"
    name = display_name[:20] if display_name else str(user_id)
    return f"{icon}{st} {name} · {category}"
