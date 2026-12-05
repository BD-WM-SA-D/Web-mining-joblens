"""Rút tập test ngành nghề (người gán) từ Tinix đã làm sạch.

    uv run python -m annotation.sample_nganh_test --per-class 20
    uv run python -m annotation.sample_nganh_test --name nganh_dev --per-class 10 --unlabeled 0         --kappa-frac 0 --seed 20261203      # tập dev người gán để xác nhận (không trùng tập test)

- Chỉ lấy tin năm 2025–2026 (giai đoạn dev/test; mô hình train trên 2022–2024).
- Phân tầng theo nhãn yếu (industry_code) để lớp nhỏ đủ mẫu tính F1; mỗi lớp tối đa --per-class tin.
  Vì phân tầng, tỉ lệ lớp trong tập này KHÔNG giống dữ liệu thật: accuracy phải tính lại theo trọng số
  (trọng số lưu trong manifest), còn macro-F1 dùng được trực tiếp.
- Lấy cả tin nhãn yếu mức "mờ" và tin không có nhãn yếu (--unlabeled), để tập không chỉ gồm tin dễ.
- Loại các tin đã dùng khi kiểm luật (data/tinix/kiem_luat_nganh_100.csv) và mọi tin đã có trong
  data/annotation/nganh_*.csv (để tập mới không trùng tập cũ).
- Không ghi đè: nếu file đích đã có thì dừng.
- Người gán không thấy ngành nguồn hay nhãn yếu; các thông tin đó chỉ nằm trong manifest.

Ghi ra data/annotation/ (đã gitignore, KHÔNG commit):
    <name>.csv              file gán chính (mở bằng Excel)
    <name>.kappa.csv        khoảng 10% tin cho người gán thứ hai (bỏ qua khi --kappa-frac 0)
    <name>.manifest.json
Dữ liệu chỉ đọc và ghi trên máy, không gửi ra ngoài.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "annotation"
CHECKED = ROOT / "data" / "tinix" / "kiem_luat_nganh_100.csv"
COLS = ["stt", "id", "ten_cong_viec", "cong_ty", "mo_ta", "yeu_cau", "nganh", "ghi_chu"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="nganh_test", help="tên file đích trong data/annotation/")
    ap.add_argument("--per-class", type=int, default=20)
    ap.add_argument("--unlabeled", type=int, default=10, help="số tin không có nhãn yếu")
    ap.add_argument("--kappa-frac", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--max-chars", type=int, default=2500)
    args = ap.parse_args()
    dst = OUT / f"{args.name}.csv"
    if dst.exists():
        raise SystemExit(f"{dst} đã có – không ghi đè file gán")

    c = pd.read_parquet(
        ROOT / "data/tinix/clean.parquet",
        columns=["id", "job_title", "company_name", "job_description", "requirements", "year", "industry_primary"],
    )
    d = c.merge(pd.read_parquet(ROOT / "data/tinix/industry.parquet"), on="id")
    d = d[d.year >= 2025]
    if CHECKED.exists():
        used = set(pd.read_csv(CHECKED, encoding="utf-8-sig", dtype=str).id)
        d = d[~d.id.astype(str).isin(used)]
    prev = set()
    for f in OUT.glob("nganh_*.csv"):
        prev |= set(pd.read_csv(f, encoding="utf-8-sig", dtype=str).id)
    d = d[~d.id.astype(str).isin(prev)]
    print(f"loại {len(prev)} tin đã có trong các tập gán trước")

    lab = d[d.industry_code.notna()]
    parts = [g.sample(min(args.per_class, len(g)), random_state=args.seed) for _, g in lab.groupby("industry_code")]
    unl = d[d.industry_code.isna()]
    parts.append(unl.sample(min(args.unlabeled, len(unl)), random_state=args.seed))
    s = pd.concat(parts).sample(frac=1, random_state=args.seed).reset_index(drop=True)

    pop = d.industry_code.fillna("(không)").value_counts()
    got = s.industry_code.fillna("(không)").value_counts()
    weights = {k: float(pop[k] / got[k]) for k in got.index}

    def cut(x: str) -> str:
        x = x or ""
        return x if len(x) <= args.max_chars else x[: args.max_chars] + " …"

    out = pd.DataFrame(
        {
            "stt": range(1, len(s) + 1),
            "id": s.id.astype(str),
            "ten_cong_viec": s.job_title,
            "cong_ty": s.company_name,
            "mo_ta": s.job_description.map(cut),
            "yeu_cau": s.requirements.map(cut),
            "nganh": "",
            "ghi_chu": "",
        }
    )[COLS]
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(dst, index=False, encoding="utf-8-sig")
    n_k = round(len(out) * args.kappa_frac)
    k = out.sample(n_k, random_state=args.seed + 1).sort_values("stt")
    if n_k:
        k.to_csv(OUT / f"{args.name}.kappa.csv", index=False, encoding="utf-8-sig")
    manifest = {
        "name": args.name,
        "seed": args.seed,
        "excluded_prev_annotation": len(prev),
        "per_class": args.per_class,
        "unlabeled": args.unlabeled,
        "years": [2025, 2026],
        "n": len(out),
        "n_kappa": len(k),
        "kappa_ids": k.id.tolist(),
        "strata": got.to_dict(),
        "population": pop.to_dict(),
        "weights": weights,
        "items": [
            {
                "id": str(r.id),
                "industry_primary": r.industry_primary,
                "weak": r.industry_code,
                "weak_src": r.industry_src,
                "weak_conf": r.industry_conf,
            }
            for r in s.itertuples()
        ],
    }
    (OUT / f"{args.name}.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(out)} tin → {dst}; {len(k)} tin gán đôi")
    print("theo tầng:", got.to_dict())


if __name__ == "__main__":
    main()
