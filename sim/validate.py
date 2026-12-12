"""Bước 6: kiểm định lô hồ sơ bằng code (phân phối biên, phân phối đồng thời, trùng lặp, độ phân tán, tỉ lệ loại)."""

from __future__ import annotations

from collections import Counter

import numpy as np
from scipy import stats

from sim.skeleton import EDU_RANK, expected_edu_marginal, gap_sd
from tinix.common import wilson


def jsd(p: np.ndarray, q: np.ndarray) -> float:
    p, q = p / p.sum(), q / q.sum()
    mix = (p + q) / 2

    def kl(a, b):
        mask = a > 0
        return float(np.sum(a[mask] * np.log2(a[mask] / b[mask])))

    return 0.5 * kl(p, mix) + 0.5 * kl(q, mix)


def _chi2(name: str, values: list, target: dict[str, float], p_min: float) -> dict:
    keys = list(target)
    obs = np.array([Counter(values)[k] for k in keys], dtype=float)
    exp = np.array([target[k] for k in keys], dtype=float)
    exp = exp / exp.sum() * obs.sum()
    keep = exp > 0
    stat, p = stats.chisquare(obs[keep], exp[keep])
    return {
        "check": f"{name}: chi-square vs target",
        "observed": {k: round(o / obs.sum(), 3) for k, o in zip(keys, obs, strict=True)},
        "target": {k: round(t, 3) for k, t in target.items()},
        "stat": f"chi2={stat:.1f}, p={p:.3f}",
        "threshold": f"p >= {p_min}",
        "pass": bool(p >= p_min),
    }


def age_bucket(age: int, buckets) -> str:
    for lo, hi in buckets:
        if lo <= age <= hi:
            return f"{lo}-{hi}"
    return "other"


def marginal_checks(recs: list[dict], r: dict, m: dict, v: dict) -> list[dict]:
    p_min = v["chi2_p_min"]
    out = [
        _chi2(
            "urban", [str(x["urban"]) for x in recs], {"True": r["urban_share"], "False": 1 - r["urban_share"]}, p_min
        ),
        _chi2("gender", [x["gender"] for x in recs], {"male": r["male_share"], "female": 1 - r["male_share"]}, p_min),
        _chi2("education", [x["education"] for x in recs], expected_edu_marginal(r), p_min),
        _chi2("industry", [x["industry"] for x in recs], m["industry_share"], p_min),
    ]
    labels = [f"{lo}-{hi}" for lo, hi in r["age_buckets"]]
    obs = Counter(age_bucket(x["age"], r["age_buckets"]) for x in recs)
    o = np.array([obs[k] for k in labels], dtype=float)
    t = np.array(r["age_weights"], dtype=float)
    d = jsd(o, t)
    out.append(
        {
            "check": "age buckets: JSD vs target",
            "observed": {k: round(c / o.sum(), 3) for k, c in zip(labels, o, strict=True)},
            "target": dict(zip(labels, r["age_weights"], strict=True)),
            "stat": f"JSD={d:.4f}",
            "threshold": f"<= {v['age_jsd_max']}",
            "pass": d <= v["age_jsd_max"],
        }
    )
    emp = [x for x in recs if x["current_status"] in ("employed_looking", "career_switcher")]
    k = sum(x["search_mode"] == "actively_seeking" for x in emp)
    a, o_ = r["actively_seeking"], r["open_if_attractive"]
    target = a / (a + o_)
    lo, hi = wilson(k, len(emp))
    out.append(
        {
            "check": "actively seeking among employed seekers (target a / (a + open))",
            "observed": round(k / max(len(emp), 1), 3),
            "target": round(target, 3),
            "stat": f"Wilson95 [{lo:.3f}; {hi:.3f}], n={len(emp)}",
            "threshold": "CI covers target",
            "pass": lo <= target <= hi,
        }
    )
    gaps = np.array([x["expectation_gap"] for x in recs])
    share = float((gaps > 0.25).mean())
    lo, hi = wilson(int((gaps > 0.25).sum()), len(gaps))
    out.append(
        {
            "check": "expectation gap > 0.25 (Robert Walters 0.35)",
            "observed": round(share, 3),
            "target": r["p_gap_over_25"],
            "stat": f"Wilson95 [{lo:.3f}; {hi:.3f}]",
            "threshold": f"abs diff <= {v['gap_share_tolerance']}",
            "pass": abs(share - r["p_gap_over_25"]) <= v["gap_share_tolerance"],
        }
    )
    drawn = np.array([x["expectation_gap_drawn"] for x in recs])
    sd = gap_sd(r["gap_mean"], r["p_gap_over_25"])
    ks = stats.kstest(drawn, stats.norm(r["gap_mean"], sd).cdf)
    out.append(
        {
            "check": f"drawn gap ~ N({r['gap_mean']}, {sd:.3f}) (KS, truncated at 0.5x-2x)",
            "observed": round(float(drawn.mean()), 3),
            "target": r["gap_mean"],
            "stat": f"KS D={ks.statistic:.3f}, p={ks.pvalue:.3f}",
            "threshold": f"p >= {p_min}",
            "pass": bool(ks.pvalue >= p_min),
        }
    )
    return out


def joint_checks(recs: list[dict], r: dict) -> dict:
    ga = r["graduation_age"]
    viol = [x["persona_id"] for x in recs if x["years_experience"] > x["age"] - ga[x["education"]]]
    tab = Counter((age_bucket(x["age"], r["age_buckets"]), x["education"], x["job_level"]) for x in recs).most_common()
    lvl_edu = Counter((x["job_level"], x["education"]) for x in recs)
    odd = {f"{lv}/{ed}": n for (lv, ed), n in lvl_edu.items() if lv in ("manager", "director") and EDU_RANK[ed] == 0}
    return {"impossible_age_edu_exp": viol, "top_cells": tab[:12], "n_cells": len(tab), "manager_director_thpt": odd}


def text_of(x: dict) -> str:
    e = x["enrichment"]
    return " | ".join(
        [
            e["short_bio"],
            "; ".join(e["target_roles"]),
            ", ".join(s["name"] for s in e["skills"]),
            e["reason_for_salary_expectation"],
        ]
    )


def near_duplicates(recs: list[dict], threshold: float) -> tuple[list[int], float, int]:
    """Chỉ số các bản ghi gần trùng (giữ bản đầu), độ phân tán = 1 − cosine trung bình, số bio trùng hệt."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    if len(recs) < 2:
        return [], float("nan"), 0
    texts = [text_of(x) for x in recs]
    X = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit_transform(texts)
    S = (X @ X.T).toarray()
    np.fill_diagonal(S, 0)
    drop = set()
    for i in range(len(recs)):
        if i in drop:
            continue
        for j in np.where(S[i, i + 1 :] >= threshold)[0] + i + 1:
            drop.add(int(j))
    n = len(recs)
    dispersion = 1 - S.sum() / (n * (n - 1))
    exact = n - len({x["enrichment"]["short_bio"].strip().lower() for x in recs})
    return sorted(drop), float(dispersion), exact


def anchor_comparisons(recs: list[dict], r: dict, m: dict, p: dict) -> list[dict]:
    """So với số của toàn lực lượng lao động [A]: lệch là CHỦ Ý (tái trọng số nền tảng), không phải lỗi."""
    ev = p["evidence"]
    n = len(recs)
    uni = sum(EDU_RANK[x["education"]] >= 3 for x in recs) / n
    youth = sum(x["age"] <= 24 for x in recs) / n
    out = [
        {"parameter": "university share", "batch": round(uni, 3), "labour_force": ev["university_share_employed"]["value"], "tier": "A"},
        {"parameter": "age <= 24 share (labour force: 15-24)", "batch": round(youth, 3), "labour_force": ev["youth_15_24_share_labour_force"]["value"], "tier": "A"},
    ]  # fmt: skip
    s = m["salary"]
    it01 = s["ind|level|band"].get("it|staff|0-1", {}).get("median_mvnd")
    out.append(
        {
            "parameter": "Tinix posted median, IT staff 0-1 yr (M VND)",
            "batch": it01,
            "labour_force": "TopCV 2024 new-hire IT 11.0 [B]",
            "tier": "C vs B",
        }
    )
    out.append(
        {
            "parameter": "Tinix posted median, staff all industries (M VND)",
            "batch": s["level"]["staff"]["median_mvnd"],
            "labour_force": "NSO mean income Q1/2026 9.0 [A]",
            "tier": "C vs A",
        }
    )
    out.append(
        {
            "parameter": "Tinix postings asking 1-3 years",
            "batch": round(m["posted_exp_share"]["1-3"], 3),
            "labour_force": "APCDA 0.5547 [B]",
            "tier": "C vs B",
        }
    )
    return out  # fmt: skip
