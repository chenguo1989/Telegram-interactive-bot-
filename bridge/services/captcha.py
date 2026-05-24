"""人机验证（数学题）。"""

from __future__ import annotations

import random
import re
from typing import Literal

from sqlalchemy.orm import Session
from telegram import Update

from bridge.models import Customer

CaptchaResult = Literal["passed", "blocked", "retry"]


def new_captcha() -> tuple[str, int]:
    a, b = random.randint(2, 9), random.randint(2, 9)
    return f"请回复数学题以验证你是真人：\n\n{a} + {b} = ?", a + b


def parse_captcha_answer(text: str) -> int | None:
    """从用户输入中提取整数答案，支持「5」「=5」「答案是 5」等。"""
    cleaned = text.strip()
    if cleaned.isdigit() or (cleaned.startswith("-") and cleaned[1:].isdigit()):
        return int(cleaned)
    m = re.search(r"-?\d+", cleaned)
    if m:
        return int(m.group())
    return None


def issue_captcha(customer: Customer) -> str:
    question, answer = new_captcha()
    customer.captcha_answer = answer
    return question


def process_captcha_answer(
    session: Session,
    customer: Customer,
    text: str,
) -> tuple[CaptchaResult, str | None]:
    """
    处理验证码回复。
    返回 (结果, 需发送给用户的文案)。
    """
    if customer.captcha_passed:
        return "passed", None

    if customer.captcha_answer is None:
        question = issue_captcha(customer)
        return "blocked", question

    value = parse_captcha_answer(text)
    if value is None:
        return "retry", "请输入数字答案（例如：8）。"

    if value != customer.captcha_answer:
        question = issue_captcha(customer)
        return "retry", f"答案不正确，请重试：\n\n{question}"

    customer.captcha_passed = True
    customer.captcha_answer = None
    session.flush()
    return "passed", None
