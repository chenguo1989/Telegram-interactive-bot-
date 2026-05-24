from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

CONFIG_PATH = Path(os.environ.get("BRIDGE_CONFIG", "config.yaml"))


@dataclass
class Settings:
    bot_token: str
    admin_group_id: int
    admin_user_ids: set[int]
    welcome_message: str
    business_hours: str | None
    timezone: str
    after_hours_message: str
    message_interval: float
    enable_captcha: bool
    sla_first_response_minutes: int
    database_url: str
    triage_rules: list[dict[str, Any]] = field(default_factory=list)
    templates: dict[str, str] = field(default_factory=dict)
    redaction_patterns: list[dict[str, str]] = field(default_factory=list)


def _parse_admin_ids(raw: str) -> set[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part:
            ids.add(int(part))
    return ids


def _load_yaml() -> dict[str, Any]:
    if not CONFIG_PATH.is_file():
        example = Path("config.example.yaml")
        if example.is_file():
            with example.open(encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        return {}
    with CONFIG_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_settings() -> Settings:
    y = _load_yaml()
    triage = y.get("triage") or {}
    redaction = y.get("redaction") or {}
    return Settings(
        bot_token=os.environ.get("BOT_TOKEN", "").strip(),
        admin_group_id=int(os.environ.get("ADMIN_GROUP_ID", "0")),
        admin_user_ids=_parse_admin_ids(os.environ.get("ADMIN_USER_IDS", "")),
        welcome_message=os.environ.get("WELCOME_MESSAGE", "你好，请直接留言。").replace("\\n", "\n"),
        business_hours=os.environ.get("BUSINESS_HOURS", "").strip() or None,
        timezone=os.environ.get("TIMEZONE", "Asia/Shanghai"),
        after_hours_message=os.environ.get(
            "AFTER_HOURS_MESSAGE",
            "当前为非工作时间，我们已记录您的消息。",
        ),
        message_interval=float(os.environ.get("MESSAGE_INTERVAL", "3")),
        enable_captcha=os.environ.get("ENABLE_CAPTCHA", "TRUE").upper() == "TRUE",
        sla_first_response_minutes=int(os.environ.get("SLA_FIRST_RESPONSE_MINUTES", "15")),
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./data/bridge.db"),
        triage_rules=triage.get("rules") or [],
        templates=y.get("templates") or {},
        redaction_patterns=redaction.get("patterns") or [],
    )
