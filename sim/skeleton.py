"""Bước 3: lấy mẫu khung hồ sơ người tìm việc. Chỉ có code quyết định con số; LLM không được sửa trường nào ở đây.

Thứ tự lấy mẫu theo đặc tả: vùng → tuổi, giới → học vấn | tuổi → ngành, cấp bậc | học vấn, ngành → số năm kinh nghiệm
→ tình trạng → lương kỳ vọng → mức chủ động tìm việc → mức gấp → thói quen tìm việc. Bản ghi vi phạm luật bị loại
kèm lý do. Hàm `assign_funnel` chạy SAU khi LLM viết phần chữ, vì nó cần `apply_style`.
"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

EDU_RANK = {"thpt": 0, "trung_cap": 1, "cao_dang": 2, "dai_hoc": 3, "sau_dai_hoc": 4}
SALARY_KEYS = ("ind|level|band|region", "ind|level|band", "ind|level", "level|band", "level")


def _pick(rng: np.random.Generator, probs: dict[str, float]) -> str:
    keys = list(probs)
    w = np.array([probs[k] for k in keys], dtype=float)
    return keys[int(rng.choice(len(keys), p=w / w.sum()))]


def gap_sd(mu: float, p_over: float, threshold: float = 0.25) -> float:
    """Độ lệch chuẩn để P(gap > threshold) = p_over khi gap ~ N(mu, sd)."""
    z = NormalDist().inv_cdf(1 - p_over)
    return (threshold - mu) / z


def exp_band(y: int) -> str:
    return "0-1" if y <= 1 else ("2-4" if y <= 4 else "5+")


def market_median(m: dict, ind: str, level: str, band: str, region: str) -> tuple[float, str, int]:
    keys = {
        "ind|level|band|region": f"{ind}|{level}|{band}|{region}",
        "ind|level|band": f"{ind}|{level}|{band}",
        "ind|level": f"{ind}|{level}",
        "level|band": f"{level}|{band}",
        "level": level,
    }
    for name in SALARY_KEYS:
        cell = m["salary"][name].get(keys[name])
        if cell:
            return cell["median_mvnd"], f"{name}={keys[name]}", cell["n"]
    raise KeyError(level)


def edu_given_age(r: dict, age: int) -> dict[str, float]:
    ga = r["graduation_age"]
    return {e: w for e, w in zip(r["edu_levels"], r["edu_weights"], strict=True) if age >= ga[e]}


def expected_edu_marginal(r: dict) -> dict[str, float]:
    out = dict.fromkeys(r["edu_levels"], 0.0)
    for (lo, hi), w in zip(r["age_buckets"], r["age_weights"], strict=True):
        for age in range(lo, hi + 1):
            p = edu_given_age(r, age)
            s = sum(p.values())
            for e, v in p.items():
                out[e] += w / (hi - lo + 1) * v / s
    return out


ENTRY_LEVELS = ("intern", "staff")
_PCT = {"10": "10", "25": "25", "50": "50"}


def min_exp(m: dict, level: str, pct: int = 25) -> int:
    """Kinh nghiệm tối thiểu của cấp bậc: phân vị `pct` của yêu cầu trong tin; cấp đầu vào là 0."""
    if level in ENTRY_LEVELS:
        return 0
    return int(math.ceil(m["exp_required_percentiles"][level][_PCT[str(pct)]]))


def level_probs(r: dict, m: dict, ind: str, edu: str, age: int) -> dict[str, float]:
    max_exp = age - r["graduation_age"][edu]
    out = {}
    for level, p in m["level_given_industry"].get(ind, {}).items():
        if level == "intern" and (age > r["intern_max_age"] or edu == "thpt"):
            continue
        if min_exp(m, level, r["seniority_exp_percentile"]) > max_exp:
            continue
        out[level] = p * m["edu_likelihood_ratio_given_level"][level][edu]
    return {k: v for k, v in out.items() if v > 0}


def check_rules(rec: dict, r: dict, m: dict) -> list[str]:
    bad = []
    age, y, level = rec["age"], rec["years_experience"], rec["job_level"]
    if y > age - 18:
        bad.append("years_experience > age - 18")
    if y > age - r["graduation_age"][rec["education"]]:
        bad.append("years_experience inconsistent with education")
    if y < min_exp(m, level, r["seniority_exp_percentile"]) or (level == "intern" and y > 1):
        bad.append("seniority inconsistent with years_experience")
    ratio = rec["salary_expectation_vnd"] / rec["market_median_vnd"]
    if not 0.5 <= ratio <= 2.0:
        bad.append(f"salary expectation {ratio:.2f}x market median")
    return bad


def sample_one(rng: np.random.Generator, r: dict, m: dict, persona_id: str) -> tuple[dict | None, list[str]]:
    # 1. vùng
    urban = bool(rng.random() < r["urban_share"])
    province = _pick(rng, m["province_share_urban"] if urban else m["province_share_rural"])
    region = {"Hồ Chí Minh": "hcm", "Hà Nội": "hanoi"}.get(province, "other")
    # 2. tuổi, giới
    b = int(rng.choice(len(r["age_buckets"]), p=np.array(r["age_weights"]) / sum(r["age_weights"])))
    lo, hi = r["age_buckets"][b]
    age = int(rng.integers(lo, hi + 1))
    gender = "male" if rng.random() < r["male_share"] else "female"
    # 3. học vấn | tuổi
    edu = _pick(rng, edu_given_age(r, age))
    # 4. ngành, cấp bậc | học vấn, ngành (chỉ cấp bậc khả thi với tuổi và học vấn)
    ind = _pick(rng, m["industry_share"])
    lp = level_probs(r, m, ind, edu, age)
    if not lp:
        return None, ["no feasible job level for age/education"]
    level = _pick(rng, lp)
    # 5. số năm kinh nghiệm
    max_exp = age - r["graduation_age"][edu]
    if level == "intern":
        years = 0
    else:
        lo_y = min_exp(m, level, r["seniority_exp_percentile"])
        a = r["experience_beta_shape"]
        years = lo_y + int(round(rng.beta(a, a) * (max_exp - lo_y)))
    # 6. tình trạng
    prev_ind = None
    if level == "intern" or (years == 0 and age <= r["graduation_age"][edu] + 1 and edu != "thpt"):
        status = "fresh_grad"
    else:
        if age < 25:
            base_u = r["youth_unemployment_urban"] if urban else r["youth_unemployment_rural"]
        else:
            base_u = r["unemployment_age_25_plus"]
        if rng.random() < min(1.0, base_u * r["unemployed_multiplier"]):
            status = "unemployed"
        elif years >= 1 and rng.random() < r["career_switcher_share"]:
            status = "career_switcher"
            prev_ind = _pick(rng, {k: v for k, v in m["industry_share"].items() if k != ind})
        else:
            status = "employed_looking"
    # 7. lương kỳ vọng = trung vị thị trường × (1 + gap)
    band = exp_band(years)
    med, cell, n_cell = market_median(m, ind, level, band, region)
    mu = r["gap_mean"]
    sd = gap_sd(mu, r["p_gap_over_25"])
    gap = float(rng.normal(mu, sd))
    step = r["salary_round_mvnd"]
    expect_m = max(step, round(med * (1 + gap) / step) * step)
    # 8. chủ động tìm hay chỉ mở lòng; người thất nghiệp và mới ra trường coi là chủ động
    if status in ("unemployed", "fresh_grad"):
        mode = "actively_seeking"
    else:
        a_, o_ = r["actively_seeking"], r["open_if_attractive"]
        mode = "actively_seeking" if rng.random() < a_ / (a_ + o_) else "open_if_attractive"
    # 9. mức gấp
    if status in ("unemployed", "fresh_grad"):
        urgency = "high"
    else:
        urgency = "medium" if mode == "actively_seeking" else "low"
    # 10. thói quen tìm việc
    ch = dict(r["channels"])
    if ind == "it" or EDU_RANK[edu] >= 3:
        ch["linkedin"] = min(0.95, ch["linkedin"] * 2)
    if EDU_RANK[edu] <= 1:
        ch["facebook_groups"] = min(0.95, ch["facebook_groups"] * 2)
        ch["zalo_groups"] = min(0.95, ch["zalo_groups"] * 2)
    channels = [c for c, p in ch.items() if rng.random() < p]
    sessions = int(rng.poisson(r["sessions_per_week"][urgency]))
    minutes = max(2, int(round(rng.lognormal(math.log(r["session_minutes_median"]), 0.5))))

    rec = {
        "persona_id": persona_id,
        "province": province,
        "region_group": region,
        "urban": urban,
        "age": age,
        "gender": gender,
        "education": edu,
        "industry": ind,
        "industry_name": m["industry_names"][ind],
        "previous_industry": prev_ind,
        "previous_industry_name": m["industry_names"][prev_ind] if prev_ind else None,
        "job_level": level,
        "years_experience": years,
        "current_status": status,
        "salary_expectation_vnd": int(round(expect_m * 1e6)),
        "market_median_vnd": int(round(med * 1e6)),
        "market_cell": cell,
        "market_cell_n": n_cell,
        "expectation_gap": round(expect_m / med - 1, 4),
        "expectation_gap_drawn": round(gap, 4),
        "search_mode": mode,
        "urgency_bucket": urgency,
        "job_search": {
            "channels": channels,
            "sessions_per_week": sessions,
            "avg_session_minutes": minutes,
            "post_tet_multiplier": r["post_tet_multiplier"],
        },
    }
    bad = check_rules(rec, r, m)
    return (None, bad) if bad else (rec, [])


def sample_pool(r: dict, m: dict, n: int, seed: int, prefix: str) -> tuple[list[dict], list[dict]]:
    """Lấy n khung hợp lệ; trả (khung, bản ghi bị loại kèm lý do). Mỗi khung có rng riêng theo (seed, chỉ số)."""
    out, rejected, i = [], [], 0
    while len(out) < n:
        rng = np.random.default_rng([seed, i])
        pid = f"{prefix}-{i:06d}"
        rec, bad = sample_one(rng, r, m, pid)
        if rec is None:
            rejected.append({"persona_id": pid, "stage": "skeleton", "reasons": bad})
        else:
            rec["seed"] = [seed, i]
            out.append(rec)
        i += 1
        if i > n * 20:
            raise RuntimeError("tỉ lệ loại khung quá cao, kiểm tra tham số")
    return out, rejected


def skeleton_for_llm(rec: dict) -> dict:
    """Phần khung gửi cho LLM: không có xác suất phễu hay thông tin nền tảng (quy tắc 6)."""
    keep = [
        "province", "urban", "age", "gender", "education", "industry_name", "previous_industry_name", "job_level",
        "years_experience", "current_status", "salary_expectation_vnd", "search_mode", "urgency_bucket",
    ]  # fmt: skip
    out = {k: rec[k] for k in keep}
    out["job_search_channels"] = rec["job_search"]["channels"]
    out["job_search_sessions_per_week"] = rec["job_search"]["sessions_per_week"]
    return out


def assign_funnel(records: list[dict], r: dict) -> None:
    """Xác suất phễu cho từng người (code). Hệ số nhân theo mức gấp và kiểu nộp là ASSUMPTION; sau đó chuẩn hóa để
    trung bình của lô đúng bằng giá trị của kịch bản."""
    if not records:
        return
    um, sm = r["urgency_click_multiplier"], r["apply_style_multiplier"]
    raw_click = np.array([um[x["urgency_bucket"]] for x in records])
    raw_apply = np.array(
        [sm[x["enrichment"]["application_behavior"]["apply_style"]] * um[x["urgency_bucket"]] for x in records]
    )
    click = np.clip(raw_click / raw_click.mean() * r["click_rate"], 0, 1)
    apply = np.clip(raw_apply / raw_apply.mean() * r["view_to_apply"], 0, 1)
    for x, c, a in zip(records, click, apply, strict=True):
        x["funnel"] = {
            "p_impression_click": round(float(c), 5),
            "p_view_apply": round(float(a), 5),
            "p_apply_interview": r["apply_to_interview"],
            "p_interview_hire": r["interview_to_hire"],
        }
