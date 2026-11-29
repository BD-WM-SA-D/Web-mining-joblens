"""WM5 – chấm tay gợi ý theo nguyện vọng: TF-IDF theo kỹ năng so với TF-IDF xếp lại theo nhóm đãi ngộ mong muốn.

    uv run python -m recsys.judge_pref profiles   # 20 bộ kỹ năng đã duyệt + nguyện vọng bốc ngẫu nhiên → 30 hồ sơ
    uv run python -m recsys.judge_pref make       # → phiếu chấm + khóa (người chấm không mở khóa)
    # người chấm điền cột `grade` (0/1/2, xem trang "huong_dan" trong phiếu)
    uv run python -m recsys.judge_pref score      # nDCG@10, P@10, bootstrap ghép cặp theo hồ sơ
    uv run python -m recsys.judge_pref kappa-make --n 50   # phiếu người chấm thứ hai (không kèm điểm người 1)
    uv run python -m recsys.judge_pref kappa      # Cohen's κ giữa hai người

- Hồ sơ: lấy 20 bộ kỹ năng đã duyệt cho lần chấm theo kỹ năng; mỗi hồ sơ được 1–2 nguyện vọng bốc ngẫu nhiên
  (seed cố định) trong `recsys.preference.WISHES`; thêm 10 biến thể (cùng kỹ năng, nguyện vọng khác) để thấy
  cùng một người mà nguyện vọng khác thì gợi ý đổi ra sao. Nguyện vọng bốc ngẫu nhiên để người soạn không chọn
  nguyện vọng có lợi cho phương pháp mới.
- Phương pháp: `tfidf` (cosine TF-IDF giữa kỹ năng hồ sơ và tiêu đề + tag + mô tả + yêu cầu, giống
  `recsys.judge_kit`) và `tfidf-pref` (`recsys.preference.rerank` trên điểm đó). Văn bản TF-IDF không có mục
  quyền lợi, nên phần kỹ năng của hai phương pháp giống hệt nhau.
- Phiếu hiện nguyên văn mục quyền lợi của tin (không tô câu luật đã bắt), để người chấm tự đọc xem tin có đáp
  ứng nguyện vọng không; lỗi của luật vì vậy cũng bị tính vào điểm.
- File hồ sơ, phiếu, khóa nằm trong data/eval/ (không commit).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import pandas as pd

from recsys.baseline import K, job_text
from recsys.judge_kit import kappa_scores, ndcg, read_profiles, read_sheet, top_k, write_sheet
from recsys.preference import WEIGHT, WISHES, load_benefits, rerank

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "data" / "eval"
BASE_PROFILES = EVAL / "wm5_profiles.csv"
PROFILES = EVAL / "wm5pref_profiles.csv"
JUDGE = EVAL / "wm5pref_judge.xlsx"
KEY = EVAL / "wm5pref_judge_key.json"
JUDGE2 = EVAL / "wm5pref_judge_k2.xlsx"
KAPPA_SEED = 20261202
SNAPSHOTS = (
    ROOT / "data" / "crawl" / "topcv" / "topcv_20261129.parquet",
    ROOT / "data" / "crawl" / "itviec-jobs" / "itviec_20261129.parquet",
)
BENEFITS = (
    ROOT / "data" / "batch" / "job_benefits_topcv_20261129.parquet",
    ROOT / "data" / "batch" / "job_benefits_itviec_20261129.parquet",
)
PROFILE_SEED = 20261129
SEED = 20261130
VARIANTS = 10
DESC_CHARS = 400
BENEFIT_CHARS = 1500

NOTES = [
    "Mỗi dòng là một cặp (hồ sơ, tin). Hồ sơ gồm kỹ năng (profile_skills) và nguyện vọng về đãi ngộ (profile_wishes).",
    "Đọc tiêu đề, tag, mô tả để xét kỹ năng; đọc cột benefits (mục quyền lợi, nguyên văn) để xét nguyện vọng.",
    "2 = hợp kỹ năng VÀ tin có đủ mọi nguyện vọng của hồ sơ.",
    "1 = hợp kỹ năng nhưng thiếu ít nhất một nguyện vọng; HOẶC kỹ năng chỉ hợp một phần mà có đủ nguyện vọng.",
    "0 = không hợp kỹ năng (kể cả khi có đủ nguyện vọng); hoặc kỹ năng chỉ hợp một phần và thiếu nguyện vọng.",
    "Nguyện vọng chỉ tính khi tin nói rõ. Ví dụ 'môi trường linh hoạt' chung chung KHÔNG tính là hybrid/remote;",
    "'lương thử việc 100%' không phải phụ cấp; 'cơ hội phát triển' chung chung không phải lộ trình thăng tiến.",
    "Cùng một tin có thể xuất hiện ở nhiều hồ sơ: chấm riêng theo từng hồ sơ. Không mở file khóa.",
]
WIDTHS = {"profile_wishes": 30, "benefits": 70}


def cmd_profiles(args) -> None:
    rng = random.Random(PROFILE_SEED)
    groups = list(WISHES)
    base = read_profiles(BASE_PROFILES)

    def draw() -> list[str]:
        return sorted(rng.sample(groups, rng.choice([1, 2])))

    out = [{"profile_id": f"{p['profile_id']}a", "skills": p["skills"], "wishes": draw()} for p in base]
    for p in rng.sample(out, VARIANTS):
        w = draw()
        while w == p["wishes"]:
            w = draw()
        out.append({"profile_id": p["profile_id"][:-1] + "b", "skills": p["skills"], "wishes": w})
    if PROFILES.exists() and not args.force:
        raise SystemExit(f"{PROFILES} đã có – dùng --force nếu chắc chắn muốn tạo lại")
    with PROFILES.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["profile_id", "skills", "wishes"])
        for p in out:
            w.writerow([p["profile_id"], ";".join(p["skills"]), ";".join(p["wishes"])])
    print(f"{len(out)} hồ sơ (seed {PROFILE_SEED}) → {PROFILES}")


def read_pref_profiles(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        wishes = [w for w in r["wishes"].split(";") if w]
        unknown = set(wishes) - set(WISHES)
        if unknown:
            raise SystemExit(f"hồ sơ {r['profile_id']}: nguyện vọng không có trong danh sách: {sorted(unknown)}")
        out.append(
            {"profile_id": r["profile_id"], "skills": [s for s in r["skills"].split(";") if s], "wishes": wishes}
        )
    return out


def load_jobs(paths=SNAPSHOTS) -> pd.DataFrame:
    return pd.concat([pd.read_parquet(p) for p in paths], ignore_index=True).drop_duplicates("job_uid")


def tfidf_scorer(df: pd.DataFrame):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    jobs = list(df["job_uid"])
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=50000)
    mat = vec.fit_transform([job_text(r) for r in df.to_dict("records")])

    def score(skills: list[str]) -> dict[str, float]:
        sims = cosine_similarity(vec.transform([" ".join(skills)]), mat)[0]
        return dict(zip(jobs, map(float, sims), strict=True))

    return score


def rankings(profiles: list[dict], df: pd.DataFrame, benefits: dict) -> dict[str, dict[str, list[str]]]:
    score = tfidf_scorer(df)
    out = {}
    for p in profiles:
        s = score(p["skills"])
        out[p["profile_id"]] = {"tfidf": top_k(s), "tfidf-pref": top_k(rerank(s, p["wishes"], benefits))}
    return out


def wish_coverage(ranked: list[str], wishes: list[str], benefits: dict) -> float:
    """Tỉ lệ tin trong top-k có đủ mọi nguyện vọng, theo luật (không phải theo người chấm)."""
    return sum(all(w in benefits.get(j, {}) for w in wishes) for j in ranked) / max(1, len(ranked))


def cmd_make(args) -> None:
    profiles = read_pref_profiles(args.profiles)
    df = load_jobs()
    info = df.set_index("job_uid")
    benefits = load_benefits(list(BENEFITS))
    key = rankings(profiles, df, benefits)
    rng = random.Random(SEED)
    rows = []
    for p in profiles:
        pool = sorted({j for lst in key[p["profile_id"]].values() for j in lst})
        rng.shuffle(pool)
        for j in pool:
            r = info.loc[j]
            tags = r.get("skill_tags")
            rows.append(
                {
                    "profile_id": p["profile_id"],
                    "profile_skills": "; ".join(p["skills"]),
                    "profile_wishes": "; ".join(WISHES[w] for w in p["wishes"]),
                    "job_uid": j,
                    "title": r.get("title"),
                    "company": r.get("company_name"),
                    "tags": "; ".join(map(str, tags)) if tags is not None else "",
                    "description": str(r.get("description") or "")[:DESC_CHARS].replace("\n", " "),
                    "benefits": str(r.get("benefits") or "")[:BENEFIT_CHARS],
                    "grade": "",
                }
            )
    if JUDGE.exists() and not args.force:
        raise SystemExit(f"{JUDGE} đã có (có thể đã chấm) – dùng --force nếu chắc chắn muốn tạo lại")
    write_sheet(rows, JUDGE, widths=WIDTHS, notes=NOTES)
    wishes = {p["profile_id"]: p["wishes"] for p in profiles}
    KEY.write_text(
        json.dumps(
            {"seed": SEED, "weight": WEIGHT, "snapshots": [p.name for p in SNAPSHOTS], "wishes": wishes, "key": key},
            ensure_ascii=False,
        ),
        "utf-8",
    )
    print(
        f"{len(key)} hồ sơ, {len(rows)} dòng cần chấm (trung bình {len(rows) / max(1, len(key)):.1f}/hồ sơ) → {JUDGE}"
    )
    for m in ("tfidf", "tfidf-pref"):
        cov = [wish_coverage(key[p][m], wishes[p], benefits) for p in key]
        print(f"  {m:11s} top-10 có đủ nguyện vọng (theo luật): {sum(cov) / len(cov):.2f}")
    print(f"khóa (người chấm không mở): {KEY}")


def paired_ci(a: list[float], b: list[float], reps: int = 2000, seed: int = SEED) -> tuple[float, float, float]:
    """Trung bình và CI95 của a − b, bootstrap ghép cặp theo hồ sơ."""
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    n = len(diffs)
    rng = random.Random(seed)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return sum(diffs) / n, boots[int(0.025 * reps)], boots[int(0.975 * reps) - 1]


def cmd_score(_args) -> None:
    meta = json.loads(KEY.read_text("utf-8"))
    key = meta["key"]
    grades: dict[str, dict[str, int]] = defaultdict(dict)
    missing = 0
    for r in read_sheet(JUDGE):
        g = r["grade"].strip()
        if g == "":
            missing += 1
            continue
        grades[r["profile_id"]][r["job_uid"]] = int(float(g))
    if missing:
        print(f"CẢNH BÁO: {missing} dòng chưa chấm – các tin đó tính là 0")
    methods = ("tfidf", "tfidf-pref")
    per = {m: [ndcg(key[p][m], grades[p]) for p in key] for m in methods}
    p1 = {m: [sum(grades[p].get(j, 0) >= 1 for j in key[p][m]) / K for p in key] for m in methods}
    p2 = {m: [sum(grades[p].get(j, 0) == 2 for j in key[p][m]) / K for p in key] for m in methods}
    n = len(key)
    print(f"{n} hồ sơ")
    for m in methods:
        print(
            f"  {m:11s} nDCG@10={sum(per[m]) / n:.3f}  P@10(≥1)={sum(p1[m]) / n:.3f}  "
            f"P@10(=2, hợp kỹ năng và đủ nguyện vọng)={sum(p2[m]) / n:.3f}"
        )
    for name, d in (("nDCG@10", per), ("P@10(=2)", p2), ("P@10(≥1)", p1)):
        mean, lo, hi = paired_ci(d["tfidf-pref"], d["tfidf"])
        print(f"  Δ {name} tfidf-pref − tfidf: {mean:+.3f}, CI95 [{lo:+.3f}; {hi:+.3f}]")


def kappa_sample(rows: list[dict], n: int, seed: int = KAPPA_SEED) -> list[dict]:
    """Rút ngẫu nhiên n dòng của phiếu người 1, xóa điểm, giữ thứ tự rút (tất định theo seed)."""
    return [{**r, "grade": ""} for r in random.Random(seed).sample(rows, min(n, len(rows)))]


def cmd_kappa_make(args) -> None:
    if JUDGE2.exists() and not args.force:
        raise SystemExit(f"{JUDGE2} đã có (có thể đã chấm) – dùng --force nếu chắc chắn muốn tạo lại")
    sample = kappa_sample(read_sheet(JUDGE), args.n)
    write_sheet(sample, JUDGE2, widths=WIDTHS, notes=NOTES)
    print(f"{len(sample)} dòng (seed {KAPPA_SEED}), cột grade để trống → {JUDGE2}")


def kappa_pairs(first: list[dict], second: list[dict]) -> list[tuple[int, int]]:
    """Cặp (điểm người 1, điểm người 2) cho các dòng cả hai cùng chấm."""
    a = {(r["profile_id"], r["job_uid"]): int(float(r["grade"])) for r in first if r["grade"].strip()}
    return [
        (a[(r["profile_id"], r["job_uid"])], int(float(r["grade"])))
        for r in second
        if r["grade"].strip() and (r["profile_id"], r["job_uid"]) in a
    ]


def cmd_kappa(_args) -> None:
    pairs = kappa_pairs(read_sheet(JUDGE), read_sheet(JUDGE2))
    a, b = [x for x, _ in pairs], [y for _, y in pairs]
    agree = sum(x == y for x, y in pairs)
    print(f"{len(pairs)} dòng cả hai cùng chấm; trùng điểm {agree} ({agree / max(1, len(pairs)):.0%})")
    for name, k in kappa_scores(a, b).items():
        print(f"  {name}: {k:.3f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("profiles")
    pr.add_argument("--force", action="store_true")
    m = sub.add_parser("make")
    m.add_argument("--profiles", type=Path, default=PROFILES)
    m.add_argument("--force", action="store_true")
    sub.add_parser("score")
    km = sub.add_parser("kappa-make")
    km.add_argument("--n", type=int, default=50)
    km.add_argument("--force", action="store_true")
    sub.add_parser("kappa")
    args = ap.parse_args()
    cmds = {
        "profiles": cmd_profiles,
        "make": cmd_make,
        "score": cmd_score,
        "kappa-make": cmd_kappa_make,
        "kappa": cmd_kappa,
    }
    cmds[args.cmd](args)


if __name__ == "__main__":
    main()
