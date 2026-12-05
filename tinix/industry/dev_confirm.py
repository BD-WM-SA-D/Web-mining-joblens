"""Xác nhận nhãn train L1 trên tập dev người gán (data/annotation/nganh_dev.csv). Theo đăng ký trước trong
experiments/results.md ("Xác nhận nhãn L1 trên dev người gán", 2026-12-03). Chỉ chạy một lần, sau khi gán xong.

    uv run python -u -m tinix.industry.dev_confirm

Ba hệ: L0-svm, L0-hybrid (hệ chính hiện tại), L1-svm (ứng viên). Cấu hình y như tinix.industry.ablation.
"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score
from sklearn.svm import LinearSVC

from experiments.runlog import save_run
from tinix.industry.ablation import rules_of
from tinix.industry.clf import ROOT, SEED, SNAPSHOT, SVM_C, TFIDF, load, sha
from tinix.industry.score_test import CHECK, CODES, macro_f1

DEV = ROOT / "data/annotation/nganh_dev.csv"
MAN = ROOT / "data/annotation/nganh_dev.manifest.json"
B = 2000
CMD = "uv run python -u -m tinix.industry.dev_confirm"


def main() -> None:
    t_all = time.time()
    man = json.loads(MAN.read_text(encoding="utf-8"))
    gold = pd.read_csv(DEV, encoding="utf-8-sig", dtype=str).fillna("")
    gold["g"] = gold.nganh.str.strip().str.upper()
    empty = (gold.g == "").sum()
    if empty:
        raise SystemExit(f"còn {empty} tin chưa gán – gán xong rồi mới chấm")
    excl = gold[~gold.g.isin(CODES)]
    print(f"dev {len(gold)} tin · loại {len(excl)} tin ngoài 15 nhóm: {excl.g.value_counts().to_dict()}")
    gold = gold[gold.g.isin(CODES)].reset_index(drop=True)

    d = load()
    d["sid"] = d.id.astype(str)
    checked = set(pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).id)
    trd = d[~d.sid.isin(checked) & (d.industry_conf == "rõ") & (d.year <= 2024)].reset_index(drop=True)
    te = gold[["id", "g"]].merge(d.assign(id=d.sid), on="id", how="left")
    assert te.text.notna().all()
    stratum = {it["id"]: (it["weak"] if isinstance(it["weak"], str) else "(không)") for it in man["items"]}
    w = np.array([man["weights"][stratum[i]] for i in te.id])
    y = te.g.values
    n = len(y)

    r_tr, ok_tr = rules_of(trd.job_title)
    r_te, ok_te = rules_of(te.job_title)
    y0 = trd.industry_code.to_numpy(dtype=object)
    y1 = np.where(ok_tr, r_tr, y0)
    vec = TfidfVectorizer(**TFIDF)
    Xtr = vec.fit_transform(trd.text)
    Xte = vec.transform(te.text)
    preds, secs = {}, {}
    for k, lab in (("L0", y0), ("L1", y1)):
        t0 = time.time()
        preds[f"{k}-svm"] = LinearSVC(C=SVM_C, random_state=SEED).fit(Xtr, lab).predict(Xte)
        secs[k] = time.time() - t0
    preds["L0-hybrid"] = np.where(ok_te, r_te, preds["L0-svm"])
    order = ["L0-svm", "L0-hybrid", "L1-svm"]

    rng = np.random.default_rng(SEED)
    boot = rng.integers(0, n, size=(B, n))

    def ci(f) -> list[float]:
        v = np.sort([f(ix) for ix in boot])
        return [round(float(v[int(0.025 * B)]), 4), round(float(v[int(0.975 * B) - 1]), 4)]

    data_train = {
        "snapshot": SNAPSHOT,
        "clean_sha256_16": sha(ROOT / "data/tinix/clean.parquet"),
        "industry_sha256_16": sha(ROOT / "data/tinix/industry.parquet"),
        "gold_sha256_16": sha(DEV),
        "train_years": [2022, 2024],
        "n_items": len(trd),
        "filter": "industry_conf == 'rõ', bỏ 100 tin kiem_luat_nganh_100",
        "tfidf": {k: list(v) if isinstance(v, tuple) else v for k, v in TFIDF.items()},
        "model": "LinearSVC",
        "C": SVM_C,
    }
    print(f"\n# Dev người gán (n={n})")
    print(f"  {'hệ':10} {'macro-F1':>8} {'CI95':>18} {'acc':>6} {'acc_w':>6}")
    for m in order:
        p = preds[m]
        ok = p == y
        met = {
            "f1_macro": macro_f1(y, p),
            "accuracy": float(ok.mean()),
            "accuracy_weighted": float((w * ok).sum() / w.sum()),
            "coverage": 1.0,
        }
        f1s = f1_score(y, p, labels=CODES, average=None, zero_division=0)
        met |= {f"f1_{c.lower()}": float(f) for c, f in zip(CODES, f1s)}
        c95 = {"f1_macro": ci(lambda ix, p=p: macro_f1(y[ix], p[ix])), "accuracy": ci(lambda ix, ok=ok: ok[ix].mean())}
        save_run(
            task="IND",
            method=f"devconfirm-{m}",
            eval_set="nganh_dev",
            split="dev",
            metrics=met,
            ids=te.id.tolist(),
            command=CMD,
            seed=SEED,
            snapshot=SNAPSHOT,
            n_gold=n,
            ci95=c95,
            train={**data_train, "label_variant": m.split("-")[0], "inference": m.split("-")[1]},
            baseline_of=None if m == "L0-hybrid" else "devconfirm-L0-hybrid",
            runtime={"seconds": round(secs[m.split("-")[0]], 1)},
        )
        print(
            f"  {m:10} {met['f1_macro']:8.3f} {str(c95['f1_macro']):>18} "
            f"{met['accuracy']:6.3f} {met['accuracy_weighted']:6.3f}"
        )

    print("\n# Ghép cặp: ΔF1 [CI95] · Δacc [CI95]")
    res = {}
    for a, b in (("L1-svm", "L0-hybrid"), ("L1-svm", "L0-svm"), ("L0-hybrid", "L0-svm")):
        pa, pb = preds[a], preds[b]
        df = macro_f1(y, pa) - macro_f1(y, pb)
        cf = ci(lambda ix, pa=pa, pb=pb: macro_f1(y[ix], pa[ix]) - macro_f1(y[ix], pb[ix]))
        ca = ci(lambda ix, pa=pa, pb=pb: (pa[ix] == y[ix]).mean() - (pb[ix] == y[ix]).mean())
        res[(a, b)] = (df, cf)
        print(f"  {a} − {b}: ΔF1 {df:+.3f} {cf} · Δacc {(pa == y).mean() - (pb == y).mean():+.3f} {ca}")

    df, cf = res[("L1-svm", "L0-hybrid")]
    print("\n# Quyết định theo quy tắc đăng ký trước")
    if df > 0:
        tail = "" if cf[0] > 0 else " (CI chứa 0: chưa phân biệt được, chọn L1-svm vì đơn giản hơn)"
        print(f"  → thay hệ chính bằng L1-svm{tail}")
    else:
        print("  → giữ hệ chính L0-hybrid; ablation trên test không được xác nhận")
    lo = res[("L1-svm", "L0-svm")][1][0]
    print(f"  → 'sửa nhãn có lợi': {'có' if lo > 0 else 'chưa kết luận được'} (cận dưới CI {lo:+.3f})")

    print("\n# F1 từng lớp")
    print("  lớp   n  " + " ".join(f"{m:>10}" for m in order))
    for c in CODES:
        row = [f1_score(y, preds[m], labels=[c], average="macro", zero_division=0) for m in order]
        print(f"  {c:5} {int((y == c).sum()):3}  " + " ".join(f"{v:10.2f}" for v in row))
    print(f"\nTổng thời gian {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
