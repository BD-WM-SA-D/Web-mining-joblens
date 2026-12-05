"""Phần dùng chung cho các bài chạy trên Tinix: đọc dữ liệu kèm ngành chính thức, tách câu, chuẩn hóa tên công việc.

Văn bản Tinix không có xuống dòng: gạch đầu dòng đã bị nối thành " - ". Hàm `unflatten` đổi lại thành xuống dòng
(trừ khi sau dấu gạch là chữ số, để không cắt "8 - 10 triệu"), rồi mỗi bài dùng hàm tách câu sẵn có của nó.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TINIX = ROOT / "data" / "tinix"
CLEAN = TINIX / "clean.parquet"
INDUSTRY = TINIX / "industry_final.parquet"
SEED = 20261205

INDUSTRY_NAMES = {
    "kd": "Kinh doanh, bán hàng, CSKH",
    "tc": "Tài chính, kế toán, ngân hàng",
    "sx": "Sản xuất, cơ khí, lao động phổ thông",
    "xd": "Xây dựng, kiến trúc, bất động sản",
    "ns": "Nhân sự, hành chính, pháp chế",
    "lg": "Logistics, vận tải",
    "mkt": "Marketing, truyền thông",
    "dl": "Du lịch, nhà hàng, khách sạn",
    "dt": "Điện, điện tử, viễn thông",
    "it": "Công nghệ thông tin",
    "gd": "Giáo dục, đào tạo",
    "tk": "Thiết kế, nghệ thuật, báo chí",
    "yt": "Y tế, dược",
    "nong": "Nông nghiệp, năng lượng, môi trường",
    "nn": "Ngôn ngữ, dịch thuật",
}

_DASH = re.compile(r"\s+-\s+(?=[^\d\s])")


def unflatten(text: str | None) -> str:
    if not isinstance(text, str):
        return ""
    return _DASH.sub("\n", text)


def load(columns: list[str]) -> pd.DataFrame:
    """Tin Tinix đã làm sạch + ngành chính thức (`industry_code`)."""
    cols = list(dict.fromkeys(["id", "year", *columns]))
    df = pd.read_parquet(CLEAN, columns=cols)
    ind = pd.read_parquet(INDUSTRY, columns=["id", "industry_code"])
    ind["industry_code"] = ind["industry_code"].astype(str).str.lower()
    df = df.merge(ind, on="id", how="inner")
    for c in df.columns:
        if str(df[c].dtype).startswith(("string", "large_string")):
            df[c] = df[c].astype(object)
    return df


def stratified_sample(df: pd.DataFrame, per_cell: int, seed: int = SEED) -> pd.DataFrame:
    """Tối đa `per_cell` tin mỗi ô (ngành × năm)."""
    parts = []
    for _, g in df.groupby(["industry_code", "year"], sort=True):
        parts.append(g.sample(min(per_cell, len(g)), random_state=seed))
    return pd.concat(parts).reset_index(drop=True)


_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}")
_TAIL = re.compile(
    r"\s*[-|/–]\s*(?:(?:tại|làm việc tại|khu vực|kv|quận|huyện|q\.?\s?\d+|nhận việc ngay|đi làm ngay|tuyển gấp|gấp)\b.*|(?:hà nội|hồ chí minh|hcm|tphcm|tp\.?\s?hcm|hn|đà nẵng|"
    r"bình dương|đồng nai|hải phòng|cần thơ|bắc ninh|long an).*|.*(?:lương|thu nhập|triệu|\d+\s*tr\b|upto|up to).*)$"
)
_PUNCT = re.compile(r"[^\w\s+#]")


def norm_title(title: str | None) -> str:
    """Tên công việc chuẩn hóa để làm nhãn liên quan đại diện cho bài gợi ý."""
    if not isinstance(title, str):
        return ""
    t = unicodedata.normalize("NFC", title).lower()
    t = _PAREN.sub(" ", t)
    for _ in range(2):
        t = _TAIL.sub("", t)
    t = _PUNCT.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p, z2 = k / n, z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def newcombe(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """Hiệu hai tỉ lệ p2 − p1 với CI95 Newcombe (phương pháp 10, dựa trên Wilson)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p2 - p1
    lo = d - ((p2 - l2) ** 2 + (u1 - p1) ** 2) ** 0.5
    hi = d + ((u2 - p2) ** 2 + (p1 - l1) ** 2) ** 0.5
    return d, lo, hi
