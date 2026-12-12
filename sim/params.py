"""Đọc file tham số `sim/params.yaml` và lấy giá trị theo kịch bản low / mid / high."""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

PARAMS = Path(__file__).with_name("params.yaml")
SCENARIOS = ("low", "mid", "high")


def load_params(path: Path = PARAMS) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def params_hash(path: Path = PARAMS) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def resolve(p: dict, scenario: str) -> dict:
    """Giá trị dùng cho một lần chạy: tham số kịch bản lấy theo `scenario`, tham số cố định lấy `mid`."""
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    s, f = p["scenarios"], p["fixed"]
    mid = {k: f[k]["mid"] for k in f if isinstance(f[k], dict) and "mid" in f[k]}
    return {
        "scenario": scenario,
        "actively_seeking": s["actively_seeking"][scenario],
        "open_if_attractive": p["evidence"]["open_if_attractive_share"]["value"],
        "click_rate": s["click_rate"][scenario],
        "view_to_apply": s["view_to_apply"][scenario],
        "apply_to_interview": s["apply_to_interview"][scenario],
        "interview_to_hire": s["interview_to_hire"][scenario],
        "urban_share": s["urban_share"][scenario],
        "age_buckets": [tuple(b) for b in s["age_weights"]["buckets"]],
        "age_weights": s["age_weights"][scenario],
        "edu_levels": s["education_weights"]["levels"],
        "edu_weights": s["education_weights"][scenario],
        "unemployed_multiplier": s["unemployed_platform_multiplier"][scenario],
        "youth_unemployment_urban": p["evidence"]["youth_unemployment"]["value"]["2025_urban"],
        "youth_unemployment_rural": p["evidence"]["youth_unemployment"]["value"]["2025_rural"],
        "p_gap_over_25": p["evidence"]["p_expects_raise_over_25pct"]["value"],
        "graduation_age": {k: v for k, v in f["graduation_age"].items() if k not in ("tier", "note")},
        "sessions_per_week": {k: v["mid"] for k, v in f["sessions_per_week"].items() if isinstance(v, dict)},
        "channels": {k: (v if isinstance(v, float | int) else v["mid"]) for k, v in f["channels"]["p"].items()},
        "urgency_click_multiplier": {k: f["urgency_click_multiplier"][k] for k in ("high", "medium", "low")},
        "apply_style_multiplier": {
            k: f["apply_style_multiplier"][k] for k in ("selective", "stretch_seeker", "spray_and_pray")
        },
        **mid,
    }
