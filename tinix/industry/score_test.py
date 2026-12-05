"""Chấm phân loại ngành trên tập test người gán (data/annotation/nganh_test.csv). Theo kế hoạch đăng ký trước
trong experiments/results.md ("Tập test ngành – đăng ký trước", 2026-12-02).

    uv run python -u -m tinix.industry.score_test

7 hệ: majority, weak-label, title-rules, tfidf-cnb, tfidf-svm (chính), tfidf-svm-title, hybrid.
Macro-F1 trên 15 nhóm (bỏ tin vàng `khac`/`?`), accuracy, accuracy theo trọng số tầng, coverage.
CI95 bootstrap 2.000 lần theo tin; so sánh hai hệ bằng bootstrap ghép cặp. Mỗi hệ ghi một file experiments/runs/.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

from tinix.industry.title_rules import G, by_title_conf
from experiments.runlog import save_run
from tinix.industry.clf import NB_ALPHA, SEED, SNAPSHOT, SVM_C, TFIDF, load, sha

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "data/annotation/nganh_test.csv"
MANIFEST = ROOT / "data/annotation/nganh_test.manifest.json"
CHECK = ROOT / "data/tinix/kiem_luat_nganh_100.csv"
CODES = list(G)  # 15 mã viết hoa
B = 2000
CMD = "uv run python -u -m tinix.industry.score_test"


def macro_f1(y, p) -> float:
    return f1_score(y, p, labels=CODES, average="macro", zero_division=0)


def main() -> None:
    t_all = time.time()
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    gold = pd.read_csv(GOLD, encoding="utf-8-sig", dtype=str).fillna("")
    gold["g"] = gold.nganh.str.strip().str.upper()
    n_all = len(gold)
    excl = gold[~gold.g.isin(CODES)]
    print(f"tập test {n_all} tin · loại {len(excl)} tin vàng ngoài 15 nhóm: {excl.g.value_counts().to_dict()}")
    gold = gold[gold.g.isin(CODES)].reset_index(drop=True)
    gold["note"] = gold.ghi_chu.str.strip() != ""

    d = load()
    checked = set(pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).id)
    trd = d[~d.id.astype(str).isin(checked) & (d.industry_conf == "rõ") & (d.year <= 2024)]
    te = gold[["id", "g", "note"]].merge(d.assign(id=d.id.astype(str)), on="id", how="left")
    assert te.text.notna().all() and len(te) == len(gold)
    stratum = {it["id"]: (it["weak"] if isinstance(it["weak"], str) else "(không)") for it in man["items"]}
    w = np.array([man["weights"][stratum[i]] for i in te.id])
    y = te.g.values
    n = len(y)
    print(f"chấm trên {n} tin · train {len(trd):,} tin (2022–2024, mức 'rõ')")

    preds: dict[str, np.ndarray] = {}
    secs: dict[str, float] = {}
    t0 = time.time()
    preds["majority"] = DummyClassifier().fit(trd.text, trd.industry_code).predict(te.text)
    secs["majority"] = time.time() - t0
    preds["weak-label"] = te.industry_code.fillna("NONE").values
    rules = [by_title_conf(t) for t in te.job_title]
    preds["title-rules"] = np.array([g or "NONE" for g, _ in rules])
    secs["weak-label"] = secs["title-rules"] = 0.0

    t0 = time.time()
    vec = TfidfVectorizer(**TFIDF)
    Xtr = vec.fit_transform(trd.text)
    Xte = vec.transform(te.text)
    t_vec = time.time() - t0
    t0 = time.time()
    preds["tfidf-cnb"] = ComplementNB(alpha=NB_ALPHA).fit(Xtr, trd.industry_code).predict(Xte)
    secs["tfidf-cnb"] = t_vec + time.time() - t0
    t0 = time.time()
    preds["tfidf-svm"] = LinearSVC(C=SVM_C, random_state=SEED).fit(Xtr, trd.industry_code).predict(Xte)
    secs["tfidf-svm"] = t_vec + time.time() - t0
    print(f"  (đã train CNB/SVM, {time.time() - t_all:.0f}s)")
    t0 = time.time()
    vt = TfidfVectorizer(**TFIDF)
    Xt = vt.fit_transform(trd.job_title + " \n " + trd.text)
    preds["tfidf-svm-title"] = (
        LinearSVC(C=SVM_C, random_state=SEED)
        .fit(Xt, trd.industry_code)
        .predict(vt.transform(te.job_title + " \n " + te.text))
    )
    secs["tfidf-svm-title"] = time.time() - t0
    preds["hybrid"] = np.array([g if c == "rõ" else s for (g, c), s in zip(rules, preds["tfidf-svm"])])
    secs["hybrid"] = secs["tfidf-svm"]

    rng = np.random.default_rng(SEED)
    boot = rng.integers(0, n, size=(B, n))

    def ci(f) -> list[float]:
        v = np.sort([f(ix) for ix in boot])
        return [round(float(v[int(0.025 * B)]), 4), round(float(v[int(0.975 * B) - 1]), 4)]

    data_train = {
        "snapshot": SNAPSHOT,
        "clean_sha256_16": sha(ROOT / "data/tinix/clean.parquet"),
        "industry_sha256_16": sha(ROOT / "data/tinix/industry.parquet"),
        "gold_sha256_16": sha(GOLD),
        "n_items": len(trd),
        "train_years": [2022, 2024],
        "filter": "industry_conf == 'rõ', bỏ 100 tin kiem_luat_nganh_100",
    }
    params = {
        "majority": {"strategy": "prior"},
        "weak-label": {"source": "industry.parquet, mọi mức; không có nhãn = sai"},
        "title-rules": {"rules": "industry_title_rules, mọi mức; không khớp = sai"},
        "tfidf-cnb": {"tfidf": TFIDF, "model": "ComplementNB", "alpha": NB_ALPHA, "input": "mô tả + yêu cầu"},
        "tfidf-svm": {"tfidf": TFIDF, "model": "LinearSVC", "C": SVM_C, "input": "mô tả + yêu cầu"},
        "tfidf-svm-title": {"tfidf": TFIDF, "model": "LinearSVC", "C": SVM_C, "input": "tên + mô tả + yêu cầu"},
        "hybrid": {"rule": "title-rules mức 'rõ'", "fallback": "tfidf-svm"},
    }
    print(f"\n# Test người gán (n={n}; loại {len(excl)} tin khac/?)")
    print(f"  {'hệ':16} {'macro-F1':>8} {'CI95':>16}   {'acc':>5} {'acc_w':>5} {'cover':>5}")
    for m, p in preds.items():
        ok = p == y
        met = {
            "f1_macro": macro_f1(y, p),
            "accuracy": float(ok.mean()),
            "accuracy_weighted": float((w * ok).sum() / w.sum()),
            "coverage": float((p != "NONE").mean()),
        }
        f1s = f1_score(y, p, labels=CODES, average=None, zero_division=0)
        met |= {f"f1_{c.lower()}": float(f) for c, f in zip(CODES, f1s)}
        c95 = {"f1_macro": ci(lambda ix, p=p: macro_f1(y[ix], p[ix])), "accuracy": ci(lambda ix, ok=ok: ok[ix].mean())}
        train = {**data_train, "params": params[m]} if m not in ("weak-label", "title-rules") else {"params": params[m]}
        save_run(
            task="IND",
            method=m,
            eval_set="nganh_test",
            split="test",
            metrics=met,
            ids=te.id.tolist(),
            command=CMD,
            seed=SEED,
            snapshot=SNAPSHOT,
            n_gold=n,
            ci95=c95,
            train=train,
            baseline_of=None if m == "majority" else "majority",
            runtime={"seconds": round(secs[m], 1)},
        )
        print(
            f"  {m:16} {met['f1_macro']:8.3f} {str(c95['f1_macro']):>16}   {met['accuracy']:.3f} "
            f"{met['accuracy_weighted']:.3f} {met['coverage']:.3f}"
        )

    print("\n# So sánh ghép cặp (Δ macro-F1, Δ accuracy) [CI95]")
    for a, b in [
        ("tfidf-svm", "majority"),
        ("hybrid", "tfidf-svm"),
        ("tfidf-svm-title", "tfidf-svm"),
        ("weak-label", "tfidf-svm"),
    ]:
        pa, pb = preds[a], preds[b]
        df = macro_f1(y, pa) - macro_f1(y, pb)
        da = float((pa == y).mean() - (pb == y).mean())
        cf = ci(lambda ix: macro_f1(y[ix], pa[ix]) - macro_f1(y[ix], pb[ix]))
        c_acc = ci(lambda ix: (pa[ix] == y[ix]).mean() - (pb[ix] == y[ix]).mean())
        print(f"  {a} − {b}: ΔF1 {df:+.3f} {cf} · Δacc {da:+.3f} {c_acc}")

    print("\n# F1 từng lớp")
    print("  lớp   n  " + " ".join(f"{m[:10]:>10}" for m in preds))
    for i, c in enumerate(CODES):
        row = [f1_score(y, p, labels=[c], average="macro", zero_division=0) for p in preds.values()]
        print(f"  {c:5} {int((y == c).sum()):3}  " + " ".join(f"{v:10.2f}" for v in row))

    print("\n# Accuracy theo ghi chú phân vân")
    for lab, msk in (("có ghi chú", te.note.values), ("không ghi chú", ~te.note.values)):
        print(
            f"  {lab:14} n={int(msk.sum()):3}  "
            + "  ".join(
                f"{m} {(preds[m][msk] == y[msk]).mean():.2f}"
                for m in ("weak-label", "title-rules", "tfidf-svm", "hybrid")
            )
        )

    for m in ("tfidf-svm", "hybrid"):
        cm = confusion_matrix(y, preds[m], labels=CODES)
        pairs = sorted(((cm[i, j], CODES[i], CODES[j]) for i in range(15) for j in range(15) if i != j), reverse=True)
        print(f"\n# {m}: nhầm nhiều nhất (vàng → đoán): " + ", ".join(f"{a}→{b} {k}" for k, a, b in pairs[:10] if k))
    print(f"\nTổng thời gian {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
