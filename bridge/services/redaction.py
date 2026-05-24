from __future__ import annotations

import re
from typing import Any


def redact_text(text: str, patterns: list[dict[str, Any]]) -> tuple[str, list[str]]:
  """返回 (脱敏后文本, 触发的规则名列表)。"""
  if not text:
    return text, []
  out = text
  hit: list[str] = []
  for p in patterns:
    name = p.get("name", "pattern")
    regex = p.get("regex")
    repl = p.get("replacement", "***")
    if not regex:
      continue
    new, n = re.subn(regex, repl, out)
    if n:
      hit.append(name)
      out = new
  return out, hit
