from __future__ import annotations

from telegram import User


def user_label(user: User) -> str:
    parts = [user.full_name]
    if user.username:
        parts.append(f"@{user.username}")
    parts.append(f"ID:{user.id}")
    return " · ".join(parts)


def customer_display(user: User) -> str:
    return user.full_name or user.username or str(user.id)


def truncate(text: str, limit: int = 3900) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 20] + "\n…(已截断)"
