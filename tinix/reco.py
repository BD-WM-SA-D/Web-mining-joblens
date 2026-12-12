"""Gợi ý việc làm theo kỹ năng trên Tinix, đánh giá offline (đăng ký trước 2026-12-05, results.md, phần C).

    uv run python -u -m tinix.reco queries     # chọn tin truy vấn (chạy trước bước phobert của tinix.skills)
    uv run python -u -m tinix.reco dev         # dò tham số trên dev
    uv run python -u -m tinix.reco test        # chấm test MỘT lần với tham số đã chọn trên dev
    uv run python -u -m tinix.reco geo-dev     # xếp lại theo tỉnh và lương: dò λ trên dev (đăng ký 2026-12-12)
    uv run python -u -m tinix.reco geo-test    # chấm test MỘT lần cho hệ có tỉnh và lương

Kho ứng viên: tin năm 2026, văn bản = mô tả + yêu cầu (không có tên công việc). Truy vấn: tin năm 2025, hồ sơ = kỹ năng
PhoBERT trích từ mô tả + yêu cầu của tin đó. Liên quan (nhãn đại diện): ứng viên cùng tên công việc đã chuẩn hóa.
Dev và test không chung tên công việc.

Phần tỉnh và lương: tỉnh và lương mong muốn của truy vấn lấy từ tin truy vấn. Thêm hai nhãn đại diện: L2 = cùng tên công
việc và tin không trái tỉnh; L3 = L2 và lương tin không dưới 0,7 lần lương truy vấn. Truy vấn không có tin liên quan
theo một nhãn thì không tính vào trung bình của nhãn đó.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

from tinix.common import ROOT, SEED, TINIX, load, norm_title, unflatten

QUERIES = TINIX / "reco_queries.json"
CHOICE = ROOT / "data" / "eval" / "tinix_reco_dev_choice.json"
GEO_CHOICE = ROOT / "data" / "eval" / "tinix_reco_geo_choice.json"
PAY_FLOOR = 0.7  # nhãn L3: lương tin không dưới PAY_FLOOR × lương truy vấn (giả định, đăng ký 2026-12-12)
LAM_P_GRID = (0.1, 0.2, 0.5, 1.0)
LAM_S_GRID = (0.05, 0.1, 0.2, 0.5)
MAX_DROP = 0.005  # mức giảm tối đa cho phép trên dev (L1 khi chọn λp, L2 khi chọn λs)
N_DEV, N_TEST = 1000, 2000
POOL_YEAR, QUERY_YEAR = 2026, 2025
MIN_REL = 3
K = 10


def query_candidates() -> list[int]:
    if QUERIES.exists():
        q = json.loads(QUERIES.read_text(encoding="utf-8"))
        return q["dev_candidates"] + q["test_candidates"]
    df = load(["job_title"])
    df["nt"] = df["job_title"].map(norm_title)
    pool_titles = Counter(df.loc[df["year"] == POOL_YEAR, "nt"])
    ok = {t for t, c in pool_titles.items() if c >= MIN_REL and t}
    cand = df[(df["year"] == QUERY_YEAR) & df["nt"].isin(ok)]
    titles = sorted(set(cand["nt"]))
    rng = random.Random(SEED)
    rng.shuffle(titles)
    dev_titles = set(titles[: len(titles) // 3])
    ids_dev = sorted(cand.loc[cand["nt"].isin(dev_titles), "id"].tolist())
    ids_test = sorted(cand.loc[~cand["nt"].isin(dev_titles), "id"].tolist())
    rng.shuffle(ids_dev)
    rng.shuffle(ids_test)
    q = {
        "dev_candidates": ids_dev[: int(N_DEV * 1.6)],
        "test_candidates": ids_test[: int(N_TEST * 1.6)],
        "n_pool_titles_ok": len(ok),
        "n_candidates": len(cand),
        "n_titles": len(titles),
    }
    QUERIES.write_text(json.dumps(q), encoding="utf-8")
    print(f"{len(cand)} tin 2025 có tên xuất hiện ≥{MIN_REL} lần trong kho 2026 ({len(titles)} tên) → {QUERIES}")
    return q["dev_candidates"] + q["test_candidates"]


# ---------- dữ liệu ----------


def build():
    from tinix.skills import DICT_OUT, SPANS_OUT

    cols = ["job_title", "job_description", "requirements", "provinces", "job_type_norm"]
    df = load(cols + ["salary_max_m", "salary_currency", "salary_negotiable"])
    df["nt"] = df["job_title"].map(norm_title)
    df["pay"] = pay_of(df)
    pool = df[df["year"] == POOL_YEAR].reset_index(drop=True)
    pool_text = (pool["job_description"].map(unflatten) + "\n" + pool["requirements"].map(unflatten)).tolist()
    d = pd.read_parquet(DICT_OUT)
    dict_sk = dict(zip(d["id"], d["skills"], strict=True))
    pool_sk = [list(dict_sk.get(i, [])) for i in pool["id"]]

    q = json.loads(QUERIES.read_text(encoding="utf-8"))
    spans = pd.read_parquet(SPANS_OUT)
    spans = spans[spans["field"] != "job_title"]
    prof = spans.groupby("job_id")["skill"].apply(lambda s: sorted(set(s))).to_dict()
    meta = df.set_index("id")
    queries = {}
    for part, n in (("dev", N_DEV), ("test", N_TEST)):
        out = []
        for i in q[f"{part}_candidates"]:
            skills = prof.get(i, [])
            if len(skills) >= 2:
                provs = meta.at[i, "provinces"]
                pay = meta.at[i, "pay"]
                out.append(
                    {
                        "id": i,
                        "skills": skills,
                        "nt": meta.at[i, "nt"],
                        "ind": meta.at[i, "industry_code"],
                        "prov": provs[0] if provs is not None and len(provs) else None,
                        "pay": None if math.isnan(pay) else float(pay),
                    }
                )
            if len(out) == n:
                break
        queries[part] = out
    by_title = defaultdict(set)
    for k, t in enumerate(pool["nt"]):
        by_title[t].add(k)
    return pool, pool_text, pool_sk, queries, by_title


# ---------- xếp hạng ----------


class Tfidf:
    def __init__(self, texts, ngram):
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.v = TfidfVectorizer(ngram_range=ngram, min_df=2, sublinear_tf=True, max_features=500000)
        self.X = self.v.fit_transform(texts)

    def scores(self, profile: list[str]) -> np.ndarray:
        q = self.v.transform([" ".join(profile)])
        return (self.X @ q.T).toarray().ravel()


class BM25:
    def __init__(self, texts, k1, b):
        from sklearn.feature_extraction.text import CountVectorizer

        self.cv = CountVectorizer(min_df=2, max_features=500000)
        tf = self.cv.fit_transform(texts).tocsc().astype(np.float32)
        dl = np.asarray(tf.sum(axis=1)).ravel()
        n = tf.shape[0]
        dfreq = np.diff(tf.indptr)
        self.idf = np.log(1 + (n - dfreq + 0.5) / (dfreq + 0.5)).astype(np.float32)
        norm = k1 * (1 - b + b * dl / dl.mean())
        tf = tf.tocoo()
        data = tf.data * (k1 + 1) / (tf.data + norm[tf.row])
        from scipy.sparse import csc_matrix

        self.W = csc_matrix((data, (tf.row, tf.col)), shape=tf.shape)

    def scores(self, profile: list[str]) -> np.ndarray:
        q = self.cv.transform([" ".join(profile)])
        cols = q.indices
        if not len(cols):
            return np.zeros(self.W.shape[0])
        return np.asarray(self.W[:, cols] @ self.idf[cols]).ravel()


class SkillIdf:
    def __init__(self, pool_sk):
        n = len(pool_sk)
        df = Counter(s for sk in pool_sk for s in set(sk))
        self.idf = {s: math.log(n / c) for s, c in df.items()}
        self.inv = defaultdict(list)
        for k, sk in enumerate(pool_sk):
            for s in set(sk):
                self.inv[s].append(k)
        self.n = n

    def scores(self, profile: list[str]) -> np.ndarray:
        sc = np.zeros(self.n)
        for s in set(profile):
            if s in self.inv:
                sc[self.inv[s]] += self.idf[s]
        return sc


def pay_of(df: pd.DataFrame) -> np.ndarray:
    """Lương tối đa (triệu VND) dùng được; NaN nếu thiếu, khác VND, ngoài 1–300 triệu hoặc "thỏa thuận"."""
    ok = (df["salary_currency"] == "VND") & df["salary_max_m"].between(1, 300)
    ok &= ~df["salary_negotiable"].fillna(False).astype(bool)
    return df["salary_max_m"].where(ok).to_numpy(dtype=float)


class GeoPay:
    """Thành phần tỉnh và lương để xếp lại (đăng ký 2026-12-12).

    Không trái tỉnh: tin có tỉnh của người dùng, hoặc remote, hoặc không ghi tỉnh. Lương: 1 nếu lương tối đa của tin
    ≥ mong muốn, lương/mong muốn nếu thấp hơn, 0,5 nếu tin không ghi lương.
    """

    def __init__(self, provinces, remote, pay: np.ndarray):
        self.n = len(pay)
        self.pay = np.asarray(pay, dtype=float)
        sets = [set(p) if p is not None and len(p) else set() for p in provinces]
        self.free = np.array([not s for s in sets]) | np.asarray(remote, dtype=bool)
        self.by_prov: dict[str, list[int]] = defaultdict(list)
        for k, s in enumerate(sets):
            for p in s:
                self.by_prov[p].append(k)

    def prov_ok(self, prov: str | None) -> np.ndarray | None:
        if not prov:
            return None
        m = self.free.copy()
        m[self.by_prov.get(prov, [])] = True
        return m

    def pay_score(self, expect: float | None) -> np.ndarray | None:
        if not expect:
            return None
        return np.where(np.isnan(self.pay), 0.5, np.minimum(1.0, self.pay / expect))

    def pay_ok(self, expect: float | None) -> np.ndarray:
        """Nhãn L3: lương tin không dưới PAY_FLOOR × mong muốn (thiếu lương ở một bên thì coi là đạt)."""
        if not expect:
            return np.ones(self.n, dtype=bool)
        return np.isnan(self.pay) | (self.pay >= PAY_FLOOR * expect)

    def add(self, sc: np.ndarray, prov: str | None, expect: float | None, lam_p: float, lam_s: float) -> np.ndarray:
        if lam_p and (m := self.prov_ok(prov)) is not None:
            sc = sc + lam_p * m
        if lam_s and (s := self.pay_score(expect)) is not None:
            sc = sc + lam_s * s
        return sc


def topk(sc: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    # phá hòa ngẫu nhiên (cố định seed) để điểm bằng nhau không thiên về thứ tự trong kho
    noise = rng.random(len(sc)) * 1e-9
    s = sc + noise
    idx = np.argpartition(-s, k)[:k]
    return idx[np.argsort(-s[idx])]


def metrics(ranked: np.ndarray, rel: set[int]) -> dict[str, float]:
    hits = [1 if int(x) in rel else 0 for x in ranked[:K]]
    dcg = sum(h / math.log2(r + 2) for r, h in enumerate(hits))
    idcg = sum(1 / math.log2(r + 2) for r in range(min(len(rel), K)))
    mrr = next((1 / (r + 1) for r, h in enumerate(hits) if h), 0.0)
    return {"ndcg@10": dcg / idcg, "p@10": sum(hits) / K, "mrr": mrr}


def evaluate(name, scorer, queries, by_title, pool_ind, beta=0.0, seed=SEED) -> list[dict]:
    rng = np.random.default_rng(seed)
    out = []
    for q in queries:
        sc = scorer(q["skills"]) if scorer else np.zeros(len(pool_ind))
        if beta:
            mx = sc.max() or 1.0
            sc = sc / mx + beta * (pool_ind == q["ind"])
        out.append({"id": q["id"], **metrics(topk(sc, K, rng), by_title[q["nt"]])})
    return out


def mean(rows, m="ndcg@10"):
    return float(np.mean([r[m] for r in rows]))


def paired(a: list[dict], b: list[dict], m="ndcg@10", n_boot=2000, seed=SEED) -> tuple[float, float, float]:
    x = np.array([r[m] for r in a]) - np.array([r[m] for r in b])
    rng = np.random.default_rng(seed)
    boots = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(n_boot)]
    return float(x.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def run(part: str) -> None:
    t0 = time.time()
    pool, pool_text, pool_sk, queries, by_title = build()
    qs = queries[part]
    pool_ind = pool["industry_code"].to_numpy()
    print(
        f"kho {len(pool)} tin · {part} {len(qs)} truy vấn · tb liên quan "
        f"{np.mean([len(by_title[q['nt']]) for q in qs]):.0f} tin/truy vấn",
        flush=True,
    )
    res: dict[str, list[dict]] = {}
    if part == "dev":
        res["random"] = evaluate("random", None, qs, by_title, pool_ind)
        res["skill-idf"] = evaluate("skill-idf", SkillIdf(pool_sk).scores, qs, by_title, pool_ind)
        tf = {}
        for ng in ((1, 1), (1, 2)):
            tf[ng] = Tfidf(pool_text, ng)
            res[f"tfidf{ng}"] = evaluate("tfidf", tf[ng].scores, qs, by_title, pool_ind)
        for k1 in (0.9, 1.5):
            for b in (0.4, 0.75):
                res[f"bm25(k1={k1},b={b})"] = evaluate("bm25", BM25(pool_text, k1, b).scores, qs, by_title, pool_ind)
        best_ng = max(tf, key=lambda ng: mean(res[f"tfidf{ng}"]))
        for beta in (0.05, 0.1, 0.2, 0.5):
            res[f"tfidf{best_ng}+ngành(β={beta})"] = evaluate(
                "tfidf+ind", tf[best_ng].scores, qs, by_title, pool_ind, beta
            )
        best_bm = max((k for k in res if k.startswith("bm25")), key=lambda k: mean(res[k]))
        best_beta = max((0.05, 0.1, 0.2, 0.5), key=lambda bt: mean(res[f"tfidf{best_ng}+ngành(β={bt})"]))
        choice = {"tfidf_ngram": list(best_ng), "bm25": best_bm, "beta": best_beta}
        CHOICE.parent.mkdir(parents=True, exist_ok=True)
        CHOICE.write_text(json.dumps(choice, ensure_ascii=False), encoding="utf-8")
        print("chọn trên dev:", choice)
    else:
        ch = json.loads(CHOICE.read_text(encoding="utf-8"))
        ng = tuple(ch["tfidf_ngram"])
        k1 = float(ch["bm25"].split("k1=")[1].split(",")[0])
        b = float(ch["bm25"].split("b=")[1].rstrip(")"))
        tf = Tfidf(pool_text, ng)
        res["random"] = evaluate("random", None, qs, by_title, pool_ind)
        res["skill-idf"] = evaluate("skill-idf", SkillIdf(pool_sk).scores, qs, by_title, pool_ind)
        res["tfidf"] = evaluate("tfidf", tf.scores, qs, by_title, pool_ind)
        res["bm25"] = evaluate("bm25", BM25(pool_text, k1, b).scores, qs, by_title, pool_ind)
        res["tfidf+ngành"] = evaluate("tfidf+ind", tf.scores, qs, by_title, pool_ind, ch["beta"])
        print("tham số (chọn trên dev):", ch)
    print("\n| Hệ | nDCG@10 | P@10 | MRR |\n|---|---|---|---|")
    for k, rows in res.items():
        print(f"| {k} | {mean(rows):.3f} | {mean(rows, 'p@10'):.3f} | {mean(rows, 'mrr'):.3f} |")
    if part == "test":
        print("\n| So sánh | Δ nDCG@10 [CI95] | Δ P@10 [CI95] |\n|---|---|---|")
        for a, bb in (("skill-idf", "random"), ("tfidf", "skill-idf"), ("bm25", "tfidf"), ("tfidf+ngành", "tfidf")):
            d1 = paired(res[a], res[bb])
            d2 = paired(res[a], res[bb], "p@10")
            print(
                f"| {a} − {bb} | {d1[0]:+.3f} [{d1[1]:+.3f}; {d1[2]:+.3f}] | {d2[0]:+.3f} [{d2[1]:+.3f}; {d2[2]:+.3f}] |"
            )
        from experiments.runlog import save_run

        for k, rows in res.items():
            save_run(
                task="WM5",
                method=f"tinix-{k}",
                eval_set="tinix_reco_title",
                split="test",
                metrics={"ndcg@10": mean(rows)},
                ids=[r["id"] for r in rows],
                command="uv run python -u -m tinix.reco test",
            )
    out = ROOT / "data" / "eval" / f"tinix_reco_{part}.json"
    out.write_text(
        json.dumps(
            {
                k: {"ndcg@10": mean(v), "p@10": mean(v, "p@10"), "mrr": mean(v, "mrr"), "n": len(v)}
                for k, v in res.items()
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"\n{time.time()-t0:.0f} giây → {out}")


# ---------- xếp lại theo tỉnh và lương (đăng ký 2026-12-12) ----------

LABELS = ("L1", "L2", "L3")


def geo_rels(queries, by_title, gp: GeoPay) -> dict[str, dict[str, set[int]]]:
    out = {}
    for q in queries:
        l1 = by_title[q["nt"]]
        m = gp.prov_ok(q["prov"])
        l2 = l1 if m is None else {k for k in l1 if m[k]}
        ok = gp.pay_ok(q["pay"])
        out[q["id"]] = {"L1": l1, "L2": l2, "L3": {k for k in l2 if ok[k]}}
    return out


def evaluate_geo(scorer, queries, rels, pool_ind, gp, beta=0.0, lam_p=0.0, lam_s=0.0, seed=SEED) -> list[dict]:
    """nDCG@10 theo từng nhãn; None nếu truy vấn không có tin liên quan theo nhãn đó. Cùng cách phá hòa như evaluate."""
    rng = np.random.default_rng(seed)
    out = []
    for q in queries:
        sc = scorer(q["skills"]) if scorer else np.zeros(len(pool_ind))
        if beta or lam_p or lam_s:
            sc = sc / (sc.max() or 1.0) + beta * (pool_ind == q["ind"])
            sc = gp.add(sc, q["prov"], q["pay"], lam_p, lam_s)
        ranked = topk(sc, K, rng)
        row = {"id": q["id"]}
        for lab, rel in rels[q["id"]].items():
            row[lab] = metrics(ranked, rel)["ndcg@10"] if rel else None
        out.append(row)
    return out


def geo_mean(rows: list[dict], lab: str) -> float:
    return float(np.mean([r[lab] for r in rows if r[lab] is not None]))


def geo_paired(a: list[dict], b: list[dict], lab: str) -> tuple[float, float, float]:
    keep = [i for i, r in enumerate(a) if r[lab] is not None]
    return paired([{"x": a[i][lab]} for i in keep], [{"x": b[i][lab]} for i in keep], "x")


def run_geo(part: str) -> None:
    t0 = time.time()
    pool, pool_text, pool_sk, queries, by_title = build()
    qs = queries[part]
    pool_ind = pool["industry_code"].to_numpy()
    remote = pool["job_type_norm"].fillna("").str.contains("remote").to_numpy()
    gp = GeoPay(pool["provinces"], remote, pool["pay"].to_numpy())
    rels = geo_rels(qs, by_title, gp)
    n_lab = {lab: sum(1 for r in rels.values() if r[lab]) for lab in LABELS}
    print(
        f"kho {len(pool)} tin · {part} {len(qs)} truy vấn · có tỉnh {sum(q['prov'] is not None for q in qs)} · "
        f"có lương {sum(q['pay'] is not None for q in qs)} · có tin liên quan theo nhãn {n_lab}",
        flush=True,
    )
    ch = json.loads(CHOICE.read_text(encoding="utf-8"))
    ng, beta = tuple(ch["tfidf_ngram"]), ch["beta"]
    tf = Tfidf(pool_text, ng)
    res: dict[str, list[dict]] = {}

    def run_one(name, scorer, b=0.0, lp=0.0, ls=0.0):
        res[name] = evaluate_geo(scorer, qs, rels, pool_ind, gp, b, lp, ls)
        print(f"  {name}: " + " · ".join(f"{lab} {geo_mean(res[name], lab):.4f}" for lab in LABELS), flush=True)

    if part == "dev":
        run_one("tfidf+ngành", tf.scores, beta)
        base = res["tfidf+ngành"]
        for lp in LAM_P_GRID:
            run_one(f"+tỉnh(λp={lp})", tf.scores, beta, lp)
        ok = [lp for lp in LAM_P_GRID if geo_mean(res[f"+tỉnh(λp={lp})"], "L1") >= geo_mean(base, "L1") - MAX_DROP]
        choice = {"tfidf_ngram": list(ng), "beta": beta, "lam_p": None, "lam_s": 0.0}
        if ok:
            lp = max(ok, key=lambda x: geo_mean(res[f"+tỉnh(λp={x})"], "L2"))
            choice["lam_p"] = lp
            ref = res[f"+tỉnh(λp={lp})"]
            for ls in LAM_S_GRID:
                run_one(f"+tỉnh+lương(λp={lp},λs={ls})", tf.scores, beta, lp, ls)
            ok_s = [
                ls
                for ls in LAM_S_GRID
                if geo_mean(res[f"+tỉnh+lương(λp={lp},λs={ls})"], "L2") >= geo_mean(ref, "L2") - MAX_DROP
            ]
            if ok_s:
                choice["lam_s"] = max(ok_s, key=lambda x: geo_mean(res[f"+tỉnh+lương(λp={lp},λs={x})"], "L3"))
        GEO_CHOICE.write_text(json.dumps(choice, ensure_ascii=False), encoding="utf-8")
        print("chọn trên dev:", choice)
    else:
        gc = json.loads(GEO_CHOICE.read_text(encoding="utf-8"))
        if gc["lam_p"] is None:
            print("dev không chọn được λp nào: không có hệ mới, không chấm test")
            return
        k1 = float(ch["bm25"].split("k1=")[1].split(",")[0])
        b = float(ch["bm25"].split("b=")[1].rstrip(")"))
        run_one("random", None)
        run_one("skill-idf", SkillIdf(pool_sk).scores)
        run_one("tfidf", tf.scores)
        run_one("bm25", BM25(pool_text, k1, b).scores)
        run_one("tfidf+ngành", tf.scores, beta)
        run_one("tfidf+ngành+tỉnh", tf.scores, beta, gc["lam_p"])
        if gc["lam_s"]:
            run_one("tfidf+ngành+tỉnh+lương", tf.scores, beta, gc["lam_p"], gc["lam_s"])
        print("tham số (chọn trên dev):", ch, gc)
    print("\n| Hệ | nDCG@10 L1 | nDCG@10 L2 | nDCG@10 L3 |\n|---|---|---|---|")
    for k, rows in res.items():
        print(f"| {k} | " + " | ".join(f"{geo_mean(rows, lab):.4f}" for lab in LABELS) + " |")
    if part == "test":
        print("\n| So sánh | Δ L1 [CI95] | Δ L2 [CI95] | Δ L3 [CI95] |\n|---|---|---|---|")
        pairs = [(k, "tfidf+ngành") for k in res if k != "tfidf+ngành"]
        if "tfidf+ngành+tỉnh+lương" in res:
            pairs.append(("tfidf+ngành+tỉnh+lương", "tfidf+ngành+tỉnh"))
        deltas = {}
        for a, bb in pairs:
            d = {lab: geo_paired(res[a], res[bb], lab) for lab in LABELS}
            deltas[f"{a} − {bb}"] = d
            print(f"| {a} − {bb} | " + " | ".join(f"{x[0]:+.4f} [{x[1]:+.4f}; {x[2]:+.4f}]" for x in d.values()) + " |")
        d = deltas["tfidf+ngành+tỉnh − tfidf+ngành"]
        better = d["L2"][1] > 0 and d["L1"][1] >= -0.01
        print(f"\nKết luận theo đăng ký: tfidf+ngành+tỉnh {'TỐT HƠN' if better else 'KHÔNG đạt điều kiện'} tfidf+ngành")
        if "tfidf+ngành+tỉnh+lương − tfidf+ngành+tỉnh" in deltas:
            keep = deltas["tfidf+ngành+tỉnh+lương − tfidf+ngành+tỉnh"]["L3"][1] > 0
            print(f"Thành phần lương: {'GIỮ' if keep else 'BỎ'} (CI Δ L3 so với hệ chỉ có tỉnh)")
    out = ROOT / "data" / "eval" / f"tinix_reco_geo_{part}.json"
    summary = {k: {lab: geo_mean(v, lab) for lab in LABELS} | {"n": len(v)} for k, v in res.items()}
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    if part == "test":
        from experiments.runlog import save_run

        names = {"L1": "tinix_reco_title", "L2": "tinix_reco_title_province", "L3": "tinix_reco_title_province_pay"}
        for k in [x for x in res if x.startswith("tfidf+ngành+")]:
            for lab in LABELS:
                save_run(
                    task="WM5",
                    method=f"tinix-{k}-{lab}",
                    eval_set=names[lab],
                    split="test",
                    metrics={"ndcg@10": geo_mean(res[k], lab)},
                    ids=[r["id"] for r in res[k] if r[lab] is not None],
                    command="uv run python -u -m tinix.reco geo-test",
                )
    print(f"\n{time.time() - t0:.0f} giây → {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["queries", "dev", "test", "geo-dev", "geo-test"])
    a = ap.parse_args()
    if a.stage == "queries":
        query_candidates()
    elif a.stage.startswith("geo-"):
        run_geo(a.stage.removeprefix("geo-"))
    else:
        run(a.stage)


if __name__ == "__main__":
    main()
