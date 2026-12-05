"""Xử lý văn bản dùng chung."""

from __future__ import annotations

import re

# Thông tin cá nhân hay gặp trong mô tả tin (người liên hệ để lại email/SĐT): che trước khi lưu hay phân tích.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.-]?\d){8,10}(?!\d)")


def mask_pii(text: str | None) -> str | None:
    if text is None:
        return None
    return PHONE_RE.sub("<PHONE>", EMAIL_RE.sub("<EMAIL>", text))
