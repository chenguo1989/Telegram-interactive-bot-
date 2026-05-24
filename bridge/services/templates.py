from __future__ import annotations

from bridge.config import Settings


def resolve_template(settings: Settings, name: str) -> str | None:
    return settings.templates.get(name)
