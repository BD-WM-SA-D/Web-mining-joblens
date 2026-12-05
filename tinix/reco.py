"""Gợi ý việc làm theo kỹ năng trên Tinix, đánh giá offline (đăng ký trước 2026-12-05, results.md, phần C).

    uv run python -u -m tinix.reco queries     # chọn tin truy vấn (chạy trước bước phobert của tinix.skills)
    uv run python -u -m tinix.reco dev         # dò tham số trên dev
    uv run python -u -m tinix.reco test        # chấm test MỘT lần với tham số đã chọn trên dev

Kho ứng viên: tin năm 2026, văn bản = mô tả + yêu cầu (không có tên công việc). Truy vấn: tin năm 2025, hồ sơ = kỹ năng
PhoBERT trích từ mô tả + yêu cầu của tin đó. Liên quan (nhãn đại diện): ứng viên cùng tên công việc đã chuẩn hóa.
Dev và test không chung tên công việc.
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

    df = load(["job_title", "job_description", "requirements"])
    df["nt"] = df["job_title"].map(norm_title)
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
                out.append({"id": i, "skills": skills, "nt": meta.at[i, "nt"], "ind": meta.at[i, "industry_code"]})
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["queries", "dev", "test"])
    a = ap.parse_args()
    if a.stage == "queries":
        query_candidates()
    else:
        run(a.stage)


if __name__ == "__main__":
    main()
