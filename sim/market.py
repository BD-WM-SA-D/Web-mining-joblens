"""Bảng thị trường [C] dựng từ Tinix (tin 2025–2026), dùng làm căn cứ cho bộ sinh hồ sơ ảo.

    uv run python -m sim.market        # dựng lại data/sim/market.json

Mọi số ở đây là số của TIN TUYỂN DỤNG (phía cầu, lương chào), không phải của người tìm việc. Bộ sinh dùng chúng như
proxy và ghi rõ điều đó trong báo cáo kiểm định.
- Lương trung vị: trung điểm khoảng lương chào (triệu VND), theo ô ngành × cấp bậc × dải kinh nghiệm × vùng, lùi về ô
  thô hơn khi ô có ít hơn `market_cell_min_n` tin.
- Tỷ lệ ngành, P(cấp bậc | ngành), P(học vấn yêu cầu | cấp bậc), phân vị kinh nghiệm yêu cầu theo cấp bậc.
- Từ vựng kỹ năng theo ngành: span PhoBERT (mở từ vựng) trên mẫu tin 2025–2026, chỉ dùng làm gợi ý cách viết.
"""

from __future__ import annotations

import json
import re
from collections import Counter

import numpy as np
import pandas as pd

from tinix.common import INDUSTRY_NAMES, ROOT, TINIX, load

OUT_DIR = ROOT / "data" / "sim"
MARKET = OUT_DIR / "market.json"
LEVELS = ["intern", "staff", "specialist", "lead", "manager", "director"]
REGIONS = ["hcm", "hanoi", "other"]
CENTRAL_CITIES = ["Hồ Chí Minh", "Hà Nội", "Đà Nẵng", "Hải Phòng", "Cần Thơ"]
EDU_POSTING = {  # học vấn người tìm việc -> mức yêu cầu trong tin
    "thpt": ["THPT", "không yêu cầu"],
    "trung_cap": ["trung cấp", "chứng chỉ"],
    "cao_dang": ["cao đẳng"],
    "dai_hoc": ["đại học"],
    "sau_dai_hoc": ["đại học"],
}
SKILL_STOP = {
    "máy", "google", "etc", "up", "set up", "setup", "văn phòng", "quản lý", "management", "nhật", "vi tính", "3d",
    "máy tính", "tiếng", "kỹ năng", "ppt", "hàn", "c", "r", "ai", "cad",
}  # fmt: skip
SKILL_KEEP_SHORT = {"5s", "c#", "go", "qa", "qc", "ui", "ux", "seo", "sql", "git", "php", "css", "aws", "erp", "crm"}


def level_of(position: str | None, job_type: str | None) -> str | None:
    p = position.lower() if isinstance(position, str) else ""
    if "thực tập" in p or "sinh viên" in p or job_type == "thực tập":
        return "intern"
    if "giám đốc" in p:
        return "director"
    if "trưởng phòng" in p or "phó phòng" in p or "quản lý" in p:
        return "manager"
    if "trưởng nhóm" in p or "giám sát" in p:
        return "lead"
    if "chuyên gia" in p:
        return "specialist"
    if "cộng tác viên" in p:
        return None  # thường bán thời gian, lương không so được
    if "nhân viên" in p or "kỹ sư" in p or "kỹ thuật viên" in p or "chuyên viên" in p:
        return "staff"
    return None


def exp_years(raw: str | None) -> float:
    if not isinstance(raw, str):
        return np.nan
    s = raw.strip().lower()
    if s in ("không", "dưới 1 năm") or s.startswith("0 -"):
        return 0.0
    m = re.match(r"(\d+)\s*(?:-\s*\d+\s*)?năm", s)
    return float(m.group(1)) if m else np.nan


def exp_band(y: float) -> str:
    return "0-1" if y <= 1 else ("2-4" if y <= 4 else "5+")


def region_of(provinces) -> tuple[str | None, str]:
    if provinces is None or len(provinces) == 0:
        return None, "other"
    p = provinces[0]
    return p, {"Hồ Chí Minh": "hcm", "Hà Nội": "hanoi"}.get(p, "other")


def _shares(counter: Counter) -> dict[str, float]:
    n = sum(counter.values())
    return {k: v / n for k, v in counter.most_common()}


def salary_table(df: pd.DataFrame, min_n: int) -> dict:
    """Trung vị theo khóa 'ind|level|band|region', kèm các ô thô hơn để lùi về."""
    v = df[df["mid"].notna() & df["level"].notna() & df["band"].notna()]
    out = {}
    keysets = {
        "ind|level|band|region": ["industry_code", "level", "band", "region"],
        "ind|level|band": ["industry_code", "level", "band"],
        "ind|level": ["industry_code", "level"],
        "level|band": ["level", "band"],
        "level": ["level"],
    }
    for name, cols in keysets.items():
        g = v.groupby(cols)["mid"].agg(["median", "count"])
        out[name] = {
            "|".join(map(str, k if isinstance(k, tuple) else (k,))): {
                "median_mvnd": float(r["median"]),
                "n": int(r["count"]),
            }
            for k, r in g.iterrows()
            if r["count"] >= min_n
        }
    return out


def skill_vocab(top: int = 40, min_jobs: int = 5) -> dict[str, list[str]]:
    sp = pd.read_parquet(TINIX / "skills_phobert_spans.parquet", columns=["job_id", "field", "skill"])
    sp = sp[sp["field"] != "job_title"]
    ind = load([]).rename(columns={"id": "job_id"})
    sp = sp.merge(ind, on="job_id")
    sp = sp[sp["year"] >= 2025]
    out = {}
    for code, g in sp.groupby("industry_code"):
        c: Counter = Counter()
        for _, s in g.groupby("job_id")["skill"]:
            c.update({x.strip() for x in s})
        seen, keep = set(), []
        for sk, n in c.most_common():
            key = sk.lower()
            if n < min_jobs or key in SKILL_STOP or key in seen:
                continue
            if len(key) < 3 and key not in SKILL_KEEP_SHORT:
                continue
            seen.add(key)
            keep.append(sk)
            if len(keep) == top:
                break
        out[code] = keep
    return out


def build(min_n: int = 30, years: tuple[int, ...] = (2025, 2026)) -> dict:
    df = load(
        ["position", "job_type_norm", "salary_min_m", "salary_max_m", "salary_currency", "salary_negotiable"]
        + ["experience_raw", "education", "provinces"]
    )
    df = df[df["year"].isin(years)].copy()
    df["level"] = [level_of(p, j) for p, j in zip(df["position"], df["job_type_norm"], strict=True)]
    df["exp"] = df["experience_raw"].map(exp_years)
    df.loc[df["level"] == "intern", "exp"] = 0.0
    df["band"] = df["exp"].map(lambda y: exp_band(y) if y == y else None)
    reg = [region_of(p) for p in df["provinces"]]
    df["province"] = [r[0] for r in reg]
    df["region"] = [r[1] for r in reg]
    mid = (df["salary_min_m"] + df["salary_max_m"]) / 2
    ok = (df["salary_currency"] == "VND") & mid.between(1, 300) & ~df["salary_negotiable"].fillna(False).astype(bool)
    df["mid"] = mid.where(ok)

    lv = df[df["level"].notna()]
    level_given_ind = {
        code: {k: v / len(g) for k, v in Counter(g["level"]).items()} for code, g in lv.groupby("industry_code")
    }
    edu_given_level = {}
    edu_all = Counter(lv["education"].dropna())
    for level, g in lv.groupby("level"):
        c = Counter(g["education"].dropna())
        n = sum(c.values())
        edu_given_level[level] = {
            e: (sum(c[x] for x in xs) / n) / max(sum(edu_all[x] for x in xs) / sum(edu_all.values()), 1e-9)
            for e, xs in EDU_POSTING.items()
        }  # tỉ số P(yêu cầu | cấp) / P(yêu cầu)
    exp_pct = {
        level: {str(q): float(np.percentile(g["exp"].dropna(), q)) for q in (10, 25, 50, 75)}
        for level, g in lv.groupby("level")
        if g["exp"].notna().any()
    }
    urban_p = Counter(p for p in df["province"].dropna() if p in CENTRAL_CITIES)
    rural_p = Counter(p for p in df["province"].dropna() if p not in CENTRAL_CITIES)

    e = df["exp"].dropna()
    market = {
        "source": "Tinix tinix_20261201, posted jobs only (demand side, offered salary ranges)",
        "years": list(years),
        "n_jobs": int(len(df)),
        "n_salary": int(df["mid"].notna().sum()),
        "min_n": min_n,
        "industry_share": _shares(Counter(df["industry_code"])),
        "industry_names": INDUSTRY_NAMES,
        "level_given_industry": level_given_ind,
        "edu_likelihood_ratio_given_level": edu_given_level,
        "exp_required_percentiles": exp_pct,
        "province_share_urban": _shares(urban_p),
        "province_share_rural": _shares(rural_p),
        "salary": salary_table(df, min_n),
        "posted_exp_share": {"1-3": float(e.between(1, 3).mean()), "3-5": float(e.between(3, 5).mean())},
        "skill_vocab": skill_vocab(),
    }
    return market


def load_market() -> dict:
    if not MARKET.exists():
        raise SystemExit(f"Chưa có {MARKET}; chạy: uv run python -m sim.market")
    return json.loads(MARKET.read_text(encoding="utf-8"))


def main() -> None:
    from sim.params import load_params

    p = load_params()
    m = build(int(p["fixed"]["market_cell_min_n"]["mid"]), tuple(p["config"]["market_years"]))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MARKET.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{m['n_jobs']} tin, {m['n_salary']} có lương VND → {MARKET}")
    print("phân vị kinh nghiệm yêu cầu theo cấp:", m["exp_required_percentiles"])
    print("trung vị theo cấp:", {k: v["median_mvnd"] for k, v in m["salary"]["level"].items()})


if __name__ == "__main__":
    main()
