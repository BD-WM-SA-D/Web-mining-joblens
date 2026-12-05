"""Đãi ngộ theo ngành và theo năm trên Tinix (đăng ký trước 2026-12-05, results.md, "Tinix mở rộng", phần B).

    uv run python -u -m tinix.benefits run          # luật đãi ngộ trên trường benefits, toàn bộ tin
    uv run python -m tinix.benefits check-sheet     # phiếu kiểm: 20 cặp (câu, nhóm) mỗi nhóm + 60 câu luật bỏ qua
    uv run python -m tinix.benefits score-check     # chấm phiếu kiểm đã điền

Luật `ie/dai_ngo_rules.py` giữ nguyên như bản đã chấm trên test crawl (macro-F1 0,861). Tách câu như lúc gán nhãn
(bỏ tiêu đề, câu cụt; che email/SĐT), sau khi đổi " - " thành xuống dòng.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

import pandas as pd

from tinix.common import INDUSTRY_NAMES, ROOT, SEED, TINIX, load, newcombe, unflatten

OUT = TINIX / "benefits.parquet"
TABLES = ROOT / "data" / "eval" / "tinix_benefits.json"
CHECK_CSV = ROOT / "data" / "annotation" / "tinix_benefit_check.csv"
MIN_DELTA = 0.01


def benefit_sentences(args: tuple[int, str]) -> tuple[int, list[str], list[tuple[str, list[str]]]]:
    from annotation.sample_dai_ngo_batch import is_fragment, mask_pii, split_sentences
    from ie.dai_ngo_rules import predict

    jid, text = args
    groups: set[str] = set()
    sents = []
    for sent in split_sentences(unflatten(text)):
        if is_fragment(sent):
            continue
        t = mask_pii(sent)
        g = sorted(predict(t))
        groups.update(g)
        sents.append((t, g))
    return jid, sorted(groups), sents


def run(workers: int) -> None:
    from ie.dai_ngo_rules import GROUPS

    t0 = time.time()
    df = load(["benefits"])
    tasks = [(int(i), str(b or "")) for i, b in zip(df["id"], df["benefits"], strict=True)]
    with Pool(workers) as pool:
        res = pool.map(benefit_sentences, tasks, chunksize=1000)
    per = pd.DataFrame([(j, g, len(s)) for j, g, s in res], columns=["id", "groups", "n_sent"])
    per.to_parquet(OUT, index=False)
    # câu mẫu cho phiếu kiểm (giữ ít để file nhỏ): mỗi tin tối đa 3 câu, 60.000 tin ngẫu nhiên
    rng = random.Random(SEED)
    keep = rng.sample(range(len(res)), 60000)
    sample_rows = [(res[k][0], t, g) for k in keep for t, g in res[k][2][:3]]
    pd.DataFrame(sample_rows, columns=["id", "sentence", "groups"]).to_parquet(
        TINIX / "benefits_sentences_sample.parquet"
    )

    meta = df[["id", "year", "industry_code"]].merge(per, on="id")
    meta = meta[meta["n_sent"] > 0]
    inds = list(INDUSTRY_NAMES)
    payload: dict = {
        "n_jobs": len(df),
        "n_with_benefits_text": len(meta),
        "by_industry": {},
        "by_year": {},
        "trend": {},
    }

    def shares(sub: pd.DataFrame) -> dict[str, float]:
        n = len(sub)
        c = Counter(g for gs in sub["groups"] for g in gs)
        return {g: c.get(g, 0) / n for g in GROUPS} | {"_n": n, "_any": float((sub["groups"].map(len) > 0).mean())}

    for i in inds:
        payload["by_industry"][i] = shares(meta[meta["industry_code"] == i])
    payload["by_industry"]["_all"] = shares(meta)
    for y, sub in meta.groupby("year"):
        payload["by_year"][int(y)] = shares(sub)

    def trend(sub: pd.DataFrame) -> list[dict]:
        a, b = sub[sub["year"] == 2022], sub[sub["year"] == 2025]
        ca = Counter(g for gs in a["groups"] for g in gs)
        cb = Counter(g for gs in b["groups"] for g in gs)
        out = []
        for g in GROUPS:
            d, lo, hi = newcombe(ca[g], len(a), cb[g], len(b))
            out.append(
                {
                    "group": g,
                    "p2022": ca[g] / len(a),
                    "p2025": cb[g] / len(b),
                    "delta": d,
                    "ci95": [lo, hi],
                    "significant": (lo > 0 or hi < 0) and abs(d) >= MIN_DELTA,
                }
            )
        return out

    payload["trend"]["_all"] = trend(meta)
    for i in inds:
        payload["trend"][i] = trend(meta[meta["industry_code"] == i])
    TABLES.parent.mkdir(parents=True, exist_ok=True)
    TABLES.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    # in bảng
    print(f"{len(df)} tin, {len(meta)} tin có câu quyền lợi; {time.time()-t0:.0f} giây\n")
    head = ["Ngành", "tin", "≥1 nhóm", *GROUPS]
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for i in [*inds, "_all"]:
        s = payload["by_industry"][i]
        print(f"| {i} | {s['_n']} | {s['_any']:.0%} | " + " | ".join(f"{s[g]:.0%}" for g in GROUPS) + " |")
    print("\n| Năm | tin | " + " | ".join(GROUPS) + " |\n|" + "---|" * (len(GROUPS) + 2))
    for y, s in payload["by_year"].items():
        print(f"| {y} | {s['_n']} | " + " | ".join(f"{s[g]:.0%}" for g in GROUPS) + " |")
    print("\n**Xu hướng 2022 → 2025 (có ý nghĩa theo quy tắc đăng ký trước)**\n")
    for k, rows in payload["trend"].items():
        sig = [r for r in rows if r["significant"]]
        f = lambda r: f"{r['group']} {r['p2022']:.0%}→{r['p2025']:.0%}"  # noqa: E731
        up = [f(r) for r in sorted(sig, key=lambda r: -r["delta"]) if r["delta"] > 0]
        dn = [f(r) for r in sorted(sig, key=lambda r: r["delta"]) if r["delta"] < 0]
        print(f"- **{k}** tăng: {', '.join(up) or '–'} · giảm: {', '.join(dn) or '–'}")
    print(f"\n→ {OUT}, {TABLES}")


def check_sheet() -> None:
    from ie.dai_ngo_rules import GROUPS

    if CHECK_CSV.exists():
        raise SystemExit(f"{CHECK_CSV} đã có, không ghi đè")
    rng = random.Random(SEED)
    s = pd.read_parquet(TINIX / "benefits_sentences_sample.parquet")
    pairs = defaultdict(list)
    none = []
    for r in s.itertuples(index=False):
        if len(r.groups):
            for g in r.groups:
                pairs[g].append(r.sentence)
        else:
            none.append(r.sentence)
    items = []
    for g in GROUPS:
        for sent in rng.sample(pairs[g], min(20, len(pairs[g]))):
            items.append({"kind": "pair", "group": g, "sentence": sent})
    for sent in rng.sample(none, 60):
        items.append({"kind": "none", "group": "", "sentence": sent})
    rng.shuffle(items)
    CHECK_CSV.parent.mkdir(parents=True, exist_ok=True)
    key = []
    with CHECK_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "stt",
                "cau",
                "nhom_luat_doan",
                "dung (1/0) – dòng có nhóm",
                "nhom_bi_bo_sot – dòng nhóm trống (ghi mã nhóm, cách nhau dấu phẩy; không có thì để 0)",
                "ghi_chu",
            ]
        )
        for k, it in enumerate(items, 1):
            w.writerow([k, it["sentence"], it["group"], "", "", ""])
            key.append({"stt": k, "kind": it["kind"], "group": it["group"]})
    CHECK_CSV.with_suffix(".key.json").write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    print(f"{len(items)} dòng → {CHECK_CSV}. Mã nhóm: {', '.join(GROUPS)}")


def score_check() -> None:
    """Precision từng nhóm (dòng có nhóm) và tỉ lệ câu bị bỏ sót (dòng luật không thấy nhóm nào)."""
    from ie.dai_ngo_rules import GROUPS

    from tinix.common import wilson

    d = pd.read_csv(CHECK_CSV, encoding="utf-8-sig", dtype=str)
    key = {k["stt"]: k for k in json.loads(CHECK_CSV.with_suffix(".key.json").read_text(encoding="utf-8"))}
    c_ok = [c for c in d.columns if c.startswith("dung")][0]
    c_miss = [c for c in d.columns if c.startswith("nhom_bi_bo_sot")][0]
    per_group: dict[str, list[int]] = defaultdict(list)
    missed: Counter = Counter()
    n_none, n_none_missed = 0, 0
    for stt, ok, miss in zip(d["stt"], d[c_ok], d[c_miss], strict=True):
        k = key[int(stt)]
        if k["kind"] == "pair":
            v = str(ok).strip()
            if v not in {"0", "1"}:
                raise SystemExit(f"dòng {stt}: cần 1/0, gặp {v!r}")
            per_group[k["group"]].append(int(v))
        else:
            v = str(miss).strip()
            if v in {"", "nan"}:
                raise SystemExit(f"dòng {stt}: dòng nhóm trống chưa điền")
            n_none += 1
            gs = [] if v == "0" else [g.strip() for g in v.split(",") if g.strip()]
            bad = [g for g in gs if g not in GROUPS]
            if bad:
                raise SystemExit(f"dòng {stt}: mã nhóm lạ {bad}")
            if gs:
                n_none_missed += 1
                missed.update(gs)
    out: dict = {"precision": {}, "missed": {}}
    print("| Nhóm | n | Precision [CI95] |\n|---|---|---|")
    tot_k = tot_n = 0
    for g in GROUPS:
        v = per_group[g]
        k, n = sum(v), len(v)
        tot_k += k
        tot_n += n
        lo, hi = wilson(k, n)
        out["precision"][g] = {"k": k, "n": n, "p": k / n, "ci95": [lo, hi]}
        print(f"| {g} | {n} | {k/n:.2f} [{lo:.2f}; {hi:.2f}] |")
    lo, hi = wilson(tot_k, tot_n)
    out["precision"]["_micro"] = {"k": tot_k, "n": tot_n, "p": tot_k / tot_n, "ci95": [lo, hi]}
    macro = sum(out["precision"][g]["p"] for g in GROUPS) / len(GROUPS)
    out["precision"]["_macro"] = macro
    print(f"| tất cả (micro) | {tot_n} | {tot_k/tot_n:.3f} [{lo:.3f}; {hi:.3f}] |\n| macro | | {macro:.3f} |")
    lo, hi = wilson(n_none_missed, n_none)
    out["missed"] = {
        "n": n_none,
        "k": n_none_missed,
        "rate": n_none_missed / n_none,
        "ci95": [lo, hi],
        "groups": dict(missed.most_common()),
    }
    print(
        f"\nCâu luật không bắt nhóm nào: {n_none_missed}/{n_none} câu thật ra có đãi ngộ "
        f"({n_none_missed/n_none:.0%}, CI95 [{lo:.0%}; {hi:.0%}]). Nhóm bị sót: {dict(missed.most_common())}"
    )
    dest = ROOT / "data" / "eval" / "tinix_benefit_check_score.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {dest}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["run", "check-sheet", "score-check"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    {"run": lambda: run(a.workers), "check-sheet": check_sheet, "score-check": score_check}[a.stage]()


if __name__ == "__main__":
    main()
