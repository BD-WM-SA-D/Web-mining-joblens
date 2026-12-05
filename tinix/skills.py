"""Trích kỹ năng trên Tinix (đăng ký trước 2026-12-05 trong results.md, mục "Tinix mở rộng", phần A).

    uv run python -u -m tinix.skills dict              # từ điển, toàn bộ 451.940 tin (đa tiến trình)
    uv run --group ml python -u -m tinix.skills phobert  # PhoBERT trên mẫu phân tầng + truy vấn bài gợi ý
    uv run python -u -m tinix.skills tables            # bảng nhu cầu theo ngành, theo năm
    uv run python -m tinix.skills check-sheet          # phiếu kiểm độ chính xác (mù, trộn hai bộ trích)
    uv run python -m tinix.skills score-check          # chấm phiếu kiểm đã điền (annotation/guideline_kiem_tinix.md)

Đầu ra (không commit): `data/tinix/skills_dict.parquet`, `data/tinix/skills_phobert_spans.parquet`,
`data/eval/tinix_skill_demand.json`, `data/annotation/tinix_skill_check.csv` (+ khóa `.key.json`).

PhoBERT giữ **mọi** span (mở từ vựng): span tra được trong từ điển thì về tên chuẩn, không thì giữ dạng viết thường.
Từ điển 200 kỹ năng gần như chỉ có IT, nên muốn thấy kỹ năng ngoài IT thì phải giữ cả span lạ.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import time
import unicodedata
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

from tinix.common import (
    INDUSTRY_NAMES,
    ROOT,
    SEED,
    TINIX,
    load,
    newcombe,
    stratified_sample,
    unflatten,
    wilson,
)

FIELDS = ("job_title", "job_description", "requirements")
FIELD_TAG = {"job_title": "t", "job_description": "d", "requirements": "r"}
DICT_OUT = TINIX / "skills_dict.parquet"
SPANS_OUT = TINIX / "skills_phobert_spans.parquet"
SAMPLE_IDS = TINIX / "skills_phobert_sample_ids.json"
SEG_CACHE = TINIX / "skill_seg_cache.jsonl"
TABLES_OUT = ROOT / "data" / "eval" / "tinix_skill_demand.json"
CHECK_CSV = ROOT / "data" / "annotation" / "tinix_skill_check.csv"
TOKEN_RE = re.compile(r"\w+[+#]*|[^\w\s]")
MAX_LEN = 256
PER_CELL = 600
MIN_SHARE_TREND = 0.01
MIN_DELTA = 0.01

# ---------- từ điển ----------

_catalog = None


def _init_dict():
    global _catalog
    from service.skills import SkillCatalog

    _catalog = SkillCatalog()


def _dict_job(args: tuple[int, str, str, str]) -> tuple[int, list[str]]:
    jid, *texts = args
    labels = {s.label for t in texts for *_, s in _catalog.extract(unflatten(t))}
    return jid, sorted(labels)


def run_dict(workers: int) -> None:
    df = load(list(FIELDS))
    t0 = time.time()
    tasks = [(int(r[0]), *(str(x or "") for x in r[1:])) for r in df[["id", *FIELDS]].itertuples(index=False)]
    with Pool(workers, initializer=_init_dict) as pool:
        res = pool.map(_dict_job, tasks, chunksize=500)
    out = pd.DataFrame(res, columns=["id", "skills"])
    out.to_parquet(DICT_OUT, index=False)
    print(f"dict: {len(out)} tin, {time.time()-t0:.0f} giây → {DICT_OUT}")


# ---------- PhoBERT ----------


def norm_span(form: str, catalog) -> str | None:
    skill = catalog.lookup(form) or catalog.lookup(form.replace(" ", ""))
    if skill:
        return skill.label
    s = unicodedata.normalize("NFC", form).lower()
    s = re.sub(r"^[^\w+#]+|[^\w+#)]+$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) < 2 or s.isdigit():
        return None
    return s


def sentences_of(row: dict) -> list[dict]:
    from annotation.sample_skill_batch import split_sentences

    out = []
    for field in FIELDS:
        text = row.get(field)
        parts = [text.strip()] if field == "job_title" and isinstance(text, str) else split_sentences(unflatten(text))
        for i, sent in enumerate(parts):
            toks = [(m.group(), m.start(), m.end()) for m in TOKEN_RE.finditer(sent)]
            if toks:
                out.append(
                    {
                        "id": f"tx{row['id']}-{FIELD_TAG[field]}{i:02d}",
                        "job_id": row["id"],
                        "field": field,
                        "text": sent,
                        "tokens": [t[0] for t in toks],
                        "offsets": [(t[1], t[2]) for t in toks],
                    }
                )
    return out


def _seg(item: tuple[str, list[str]]) -> tuple[str, list]:
    from ie.phobert import segment

    sid, tokens = item
    return sid, [[u, idx] for u, idx in segment(tokens)]


def segment_all(sents: list[dict], workers: int) -> dict[str, list]:
    seg: dict[str, list] = {}
    if SEG_CACHE.exists():
        with SEG_CACHE.open(encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                seg[r["id"]] = r["units"]
    todo = [(s["id"], s["tokens"]) for s in sents if s["id"] not in seg]
    print(f"tách từ: {len(todo)} câu mới (cache {len(seg)})", flush=True)
    t0 = time.time()
    with Pool(workers) as pool, SEG_CACHE.open("a", encoding="utf-8") as f:
        for k, (sid, units) in enumerate(pool.imap_unordered(_seg, todo, chunksize=200), 1):
            seg[sid] = units
            f.write(json.dumps({"id": sid, "units": units}, ensure_ascii=False) + "\n")
            if k % 50000 == 0:
                print(f"  {k}/{len(todo)} câu, {time.time()-t0:.0f} giây", flush=True)
    return seg


def phobert_ids(df: pd.DataFrame) -> list[int]:
    from tinix.reco import query_candidates

    sample = stratified_sample(df, PER_CELL)
    ids = set(sample["id"].tolist()) | set(query_candidates())
    return sorted(ids)


def run_phobert(workers: int, limit: int | None, model_dir: Path) -> None:
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    from ie.phobert import predict
    from service.skills import SkillCatalog

    df = load(list(FIELDS))
    ids = phobert_ids(df)
    if not limit:
        SAMPLE_IDS.write_text(json.dumps(ids), encoding="utf-8")
    else:
        ids = random.Random(SEED).sample(ids, limit)
    rows = df[df["id"].isin(set(ids))].to_dict("records")
    sents = [s for r in rows for s in sentences_of(r)]
    print(f"{len(rows)} tin, {len(sents)} câu", flush=True)
    seg = segment_all(sents, workers)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForTokenClassification.from_pretrained(model_dir).to(device).eval()
    catalog = SkillCatalog()
    out = []
    t0 = time.time()
    chunk = 20000
    for c in range(0, len(sents), chunk):
        part = sents[c : c + chunk]
        prep = [{"id": s["id"], "tokens": s["tokens"], "units": [(u, idx) for u, idx in seg[s["id"]]]} for s in part]
        pred = predict(model, tok, prep, MAX_LEN, device, bs=64)
        for s, tags in zip(part, pred, strict=True):
            start = None
            for k, tag in enumerate([*tags, "O"]):
                if start is not None and not tag.startswith("I-"):
                    a, b = s["offsets"][start][0], s["offsets"][k - 1][1]
                    form = s["text"][a:b]
                    label = norm_span(form, catalog)
                    if label:
                        out.append(
                            {
                                "job_id": s["job_id"],
                                "field": s["field"],
                                "sent_id": s["id"],
                                "span": form,
                                "skill": label,
                                "in_dict": catalog.lookup(form) is not None,
                                "sentence": s["text"],
                            }
                        )
                    start = None
                if tag.startswith("B-"):
                    start = k
        print(f"  {min(c+chunk, len(sents))}/{len(sents)} câu, {time.time()-t0:.0f} giây", flush=True)
    dest = SPANS_OUT if not limit else SPANS_OUT.with_name("skills_phobert_spans.trial.parquet")
    pd.DataFrame(out).to_parquet(dest, index=False)
    print(f"phobert: {len(out)} span → {dest}")


# ---------- bảng ----------


def log_odds(group: Counter, rest: Counter, prior: Counter, alpha: float = 100.0) -> dict[str, float]:
    n_prior = sum(prior.values()) or 1
    n_g, n_r = sum(group.values()), sum(rest.values())
    out = {}
    for term in set(group) | set(rest):
        a0 = alpha * prior.get(term, 0) / n_prior
        yg, yr = group.get(term, 0) + a0, rest.get(term, 0) + a0
        if yg <= 0 or yr <= 0:
            continue
        out[term] = (math.log(yg / (n_g + alpha - yg)) - math.log(yr / (n_r + alpha - yr))) / math.sqrt(1 / yg + 1 / yr)
    return out


def weighted_share(sets: dict[tuple[str, int], list[set[str]]], pop: dict[tuple[str, int], int], cells) -> Counter:
    """% tin toàn thị trường từ mẫu phân tầng, cân theo số tin thật của từng ô."""
    total = sum(pop[c] for c in cells)
    share: Counter = Counter()
    for c in cells:
        n = len(sets[c])
        if not n:
            continue
        cnt = Counter(s for x in sets[c] for s in x)
        for s, k in cnt.items():
            share[s] += pop[c] / total * k / n
    return share


def tables(per_job: dict[int, set[str]], meta: pd.DataFrame, pop: dict[tuple[str, int], int], name: str) -> dict:
    meta = meta[meta["id"].isin(per_job)]
    cells: dict[tuple[str, int], list[set[str]]] = defaultdict(list)
    for r in meta.itertuples(index=False):
        cells[(r.industry_code, int(r.year))].append(per_job[r.id])
    inds = sorted({c[0] for c in cells})
    years = sorted({c[1] for c in cells})
    res: dict = {"extractor": name, "n_jobs": len(meta), "coverage": {}, "top": {}, "distinctive": {}, "trend": {}}

    by_ind = {i: [s for y in years for s in cells.get((i, y), [])] for i in inds}
    for i in inds:
        sets = by_ind[i]
        n = len(sets)
        has = sum(1 for s in sets if s)
        res["coverage"][i] = {"n": n, "has_skill": has / n, "mean_skills": sum(len(s) for s in sets) / n}
        cnt = Counter(s for x in sets for s in x)
        res["top"][i] = [{"skill": s, "k": k, "share": k / n, "ci95": wilson(k, n)} for s, k in cnt.most_common(10)]
    counts = {i: Counter(s for x in by_ind[i] for s in x) for i in inds}
    prior: Counter = Counter()
    for c in counts.values():
        prior.update(c)
    for i in inds:
        rest: Counter = Counter()
        for j in inds:
            if j != i:
                rest.update(counts[j])
        z = log_odds(counts[i], rest, prior)
        res["distinctive"][i] = sorted(z.items(), key=lambda kv: -kv[1])[:8]

    # toàn thị trường theo năm (cân theo ô)
    res["market_by_year"] = {}
    for y in years:
        cs = [(i, y) for i in inds if (i, y) in cells]
        sh = weighted_share(cells, pop, cs)
        res["market_by_year"][y] = dict(sh.most_common(40))

    # xu hướng 2022 → 2025, từng ngành và toàn thị trường (toàn thị trường: n hiệu dụng = tổng mẫu, xấp xỉ)
    def trend(sets_a: list[set[str]], sets_b: list[set[str]], share_a=None, share_b=None) -> list[dict]:
        na, nb = len(sets_a), len(sets_b)
        ca = Counter(s for x in sets_a for s in x)
        cb = Counter(s for x in sets_b for s in x)
        out = []
        for s in set(ca) | set(cb):
            pa = share_a[s] if share_a is not None else ca[s] / na
            pb = share_b[s] if share_b is not None else cb[s] / nb
            if max(pa, pb) < MIN_SHARE_TREND:
                continue
            ka, kb = round(pa * na), round(pb * nb)
            d, lo, hi = newcombe(ka, na, kb, nb)
            sig = (lo > 0 or hi < 0) and abs(d) >= MIN_DELTA
            out.append({"skill": s, "p2022": pa, "p2025": pb, "delta": d, "ci95": [lo, hi], "significant": sig})
        return sorted(out, key=lambda r: -r["delta"])

    for i in inds:
        a, b = cells.get((i, 2022), []), cells.get((i, 2025), [])
        if len(a) >= 50 and len(b) >= 50:
            res["trend"][i] = trend(a, b)
    all_a = [s for i in inds for s in cells.get((i, 2022), [])]
    all_b = [s for i in inds for s in cells.get((i, 2025), [])]
    sh_a = weighted_share(cells, pop, [(i, 2022) for i in inds if (i, 2022) in cells])
    sh_b = weighted_share(cells, pop, [(i, 2025) for i in inds if (i, 2025) in cells])
    res["trend"]["_market"] = trend(all_a, all_b, sh_a, sh_b)
    return res


def fmt(res: dict) -> str:
    L = [
        f"### Bộ trích `{res['extractor']}` ({res['n_jobs']} tin)\n",
        "| Ngành | tin | % có kỹ năng | KN/tin | Top 5 (% tin) |",
        "|---|---|---|---|---|",
    ]
    for i, c in sorted(res["coverage"].items(), key=lambda kv: -kv[1]["n"]):
        top = ", ".join(f"{t['skill']} {t['share']:.0%}" for t in res["top"][i][:5])
        L.append(f"| {i} | {c['n']} | {c['has_skill']:.0%} | {c['mean_skills']:.1f} | {top} |")
    L += ["", "| Ngành | Kỹ năng đặc trưng (z) |", "|---|---|"]
    for i, terms in res["distinctive"].items():
        L.append(f"| {i} | " + ", ".join(f"{t} ({z:+.0f})" for t, z in terms[:6]) + " |")
    L += ["", "**Xu hướng 2022 → 2025 (chỉ dòng có ý nghĩa theo quy tắc đăng ký trước)**", ""]
    for key, rows in res["trend"].items():
        sig = [r for r in rows if r["significant"]]
        up = [r for r in sig if r["delta"] > 0][:6]
        down = sorted([r for r in sig if r["delta"] < 0], key=lambda r: r["delta"])[:6]
        f = lambda r: f"{r['skill']} {r['p2022']:.1%}→{r['p2025']:.1%}"  # noqa: E731
        L.append(f"- **{key}** tăng: {', '.join(map(f, up)) or '–'} · giảm: {', '.join(map(f, down)) or '–'}")
    return "\n".join(L)


def run_tables() -> None:
    meta = load([])[["id", "year", "industry_code"]]
    pop = meta.groupby(["industry_code", "year"]).size().to_dict()
    pop = {(k[0], int(k[1])): v for k, v in pop.items()}
    sample_ids = set(json.loads(SAMPLE_IDS.read_text(encoding="utf-8")))
    strat = set(stratified_sample(meta, PER_CELL)["id"])

    d = pd.read_parquet(DICT_OUT)
    dict_all = {int(r.id): set(r.skills) for r in d.itertuples(index=False)}
    spans = pd.read_parquet(SPANS_OUT)
    ph: dict[int, set[str]] = {i: set() for i in sample_ids & strat}
    for r in spans.itertuples(index=False):
        if r.job_id in ph:
            ph[r.job_id].add(r.skill)
    dict_sample = {i: dict_all[i] for i in ph}

    payload = {
        "phobert_sample": tables(ph, meta, pop, "phobert (mẫu phân tầng)"),
        "dict_sample": tables(dict_sample, meta, pop, "dict (cùng mẫu)"),
        "dict_all": tables(dict_all, meta, pop, "dict (toàn bộ)"),
    }
    # mẫu có đại diện được toàn bộ không: so % tin có kỹ năng (dict) mẫu cân trọng số với toàn bộ
    payload["novel_share"] = float((~spans["in_dict"]).mean())
    TABLES_OUT.parent.mkdir(parents=True, exist_ok=True)
    TABLES_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for k in ("phobert_sample", "dict_sample", "dict_all"):
        print(fmt(payload[k]), "\n")
    print(f"span phobert ngoài từ điển: {payload['novel_share']:.1%}\n→ {TABLES_OUT}")


# ---------- phiếu kiểm ----------


def run_check_sheet() -> None:
    if CHECK_CSV.exists():
        raise SystemExit(f"{CHECK_CSV} đã có, không ghi đè")
    rng = random.Random(SEED)
    meta = load(["job_title"])[["id", "industry_code", "job_title"]]
    ind = dict(zip(meta["id"], meta["industry_code"], strict=True))
    strat = set(stratified_sample(load([])[["id", "year", "industry_code"]], PER_CELL)["id"])
    spans = pd.read_parquet(SPANS_OUT)
    spans = spans[spans["job_id"].isin(strat)]
    items = []
    for code in INDUSTRY_NAMES:
        pool = spans[spans["job_id"].map(ind) == code].to_dict("records")
        for r in rng.sample(pool, min(20, len(pool))):
            items.append({"src": "phobert", "industry": code, "sentence": r["sentence"], "span": r["span"]})
    # dict: span trên câu (tách câu như phobert) của các tin trong cùng mẫu
    from annotation.sample_skill_batch import split_sentences
    from service.skills import SkillCatalog

    cat = SkillCatalog()
    rows = load(list(FIELDS))
    rows = rows[rows["id"].isin(strat)]
    for code in INDUSTRY_NAMES:
        g = rows[rows["industry_code"] == code].sample(frac=1, random_state=SEED)
        got = []
        for r in g.to_dict("records"):
            for f in ("job_description", "requirements"):
                for sent in split_sentences(unflatten(r[f])):
                    for a, b, form, _ in cat.extract(sent):
                        got.append({"src": "dict", "industry": code, "sentence": sent, "span": form})
            if len(got) >= 60:
                break
        items += rng.sample(got, min(10, len(got)))
    rng.shuffle(items)
    key = []
    CHECK_CSV.parent.mkdir(parents=True, exist_ok=True)
    with CHECK_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["stt", "cau", "doan_duoc_bat", "dung (1 = đúng / 2 = đúng nhưng lệch ranh giới / 0 = sai)", "ghi_chu"]
        )
        for k, it in enumerate(items, 1):
            w.writerow([k, it["sentence"], it["span"], "", ""])
            key.append({"stt": k, "src": it["src"], "industry": it["industry"]})
    CHECK_CSV.with_suffix(".key.json").write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    print(f"{len(items)} dòng → {CHECK_CSV}")


def run_score_check() -> None:
    """Precision chặt (chỉ 1) và lỏng (1 hoặc 2) theo bộ trích và theo ngành, CI95 Wilson."""
    d = pd.read_csv(CHECK_CSV, encoding="utf-8-sig", dtype=str)
    key = {k["stt"]: k for k in json.loads(CHECK_CSV.with_suffix(".key.json").read_text(encoding="utf-8"))}
    col = [c for c in d.columns if c.startswith("dung")][0]
    rows = []
    for stt, span, val in zip(d["stt"], d["doan_duoc_bat"], d[col], strict=True):
        v = str(val).strip()
        if v not in {"0", "1", "2"}:
            raise SystemExit(f"dòng {stt}: giá trị lạ {v!r}")
        k = key[int(stt)]
        rows.append({"src": k["src"], "industry": k["industry"], "v": int(v), "span": span})
    df = pd.DataFrame(rows)

    def prec(sub: pd.DataFrame) -> dict:
        n = len(sub)
        k1, k12 = int((sub["v"] == 1).sum()), int((sub["v"] >= 1).sum())
        return {
            "n": n,
            "strict": k1 / n,
            "strict_ci": wilson(k1, n),
            "lenient": k12 / n,
            "lenient_ci": wilson(k12, n),
            "k1": k1,
            "k12": k12,
        }

    out: dict = {"overall": {}, "by_industry": {}}
    print("| Bộ trích | n | P chặt [CI95] | P lỏng [CI95] |\n|---|---|---|---|")
    for src in ("phobert", "dict"):
        p = prec(df[df["src"] == src])
        out["overall"][src] = p
        print(
            f"| {src} | {p['n']} | {p['strict']:.3f} [{p['strict_ci'][0]:.3f}; {p['strict_ci'][1]:.3f}] | "
            f"{p['lenient']:.3f} [{p['lenient_ci'][0]:.3f}; {p['lenient_ci'][1]:.3f}] |"
        )
    a, b = out["overall"]["phobert"], out["overall"]["dict"]
    for m, kk in (("strict", "k1"), ("lenient", "k12")):
        dlt, lo, hi = newcombe(b[kk], b["n"], a[kk], a["n"])
        out[f"phobert_minus_dict_{m}"] = [dlt, lo, hi]
        print(f"phobert − dict ({m}): {dlt:+.3f} [{lo:+.3f}; {hi:+.3f}] (Newcombe, hai mẫu độc lập)")
    print("\n| Ngành | phobert n | P chặt | P lỏng | dict n | P chặt | P lỏng |\n|---|---|---|---|---|---|---|")
    for i in INDUSTRY_NAMES:
        pa = prec(df[(df["src"] == "phobert") & (df["industry"] == i)])
        pb = prec(df[(df["src"] == "dict") & (df["industry"] == i)])
        out["by_industry"][i] = {"phobert": pa, "dict": pb}
        print(
            f"| {i} | {pa['n']} | {pa['strict']:.2f} | {pa['lenient']:.2f} | {pb['n']} | {pb['strict']:.2f} | "
            f"{pb['lenient']:.2f} |"
        )
    it = df["industry"] == "it"
    for src in ("phobert", "dict"):
        p = prec(df[(df["src"] == src) & ~it])
        out["overall"][f"{src}_non_it"] = p
        print(
            f"{src} ngoài IT: n {p['n']}, P chặt {p['strict']:.3f} [{p['strict_ci'][0]:.3f}; {p['strict_ci'][1]:.3f}],"
            f" P lỏng {p['lenient']:.3f}"
        )
    print("\nSpan bị chấm 0:")
    for r in df[df["v"] == 0].itertuples(index=False):
        print(f"  [{r.src}/{r.industry}] {r.span}")
    dest = ROOT / "data" / "eval" / "tinix_skill_check_score.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {dest}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["dict", "phobert", "tables", "check-sheet", "score-check"])
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--limit", type=int, help="chỉ chạy N tin (đo tốc độ)")
    ap.add_argument("--model", type=Path, default=ROOT / "data" / "models" / "skill-extractor")
    a = ap.parse_args()
    if a.stage == "dict":
        run_dict(a.workers)
    elif a.stage == "phobert":
        run_phobert(a.workers, a.limit, a.model)
    elif a.stage == "tables":
        run_tables()
    elif a.stage == "score-check":
        run_score_check()
    else:
        run_check_sheet()


if __name__ == "__main__":
    main()
