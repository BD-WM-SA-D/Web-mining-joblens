"""Ablation nguồn nhãn train cho phân loại ngành. Theo lưới đăng ký trước trong experiments/results.md
("Ablation nguồn nhãn train – đăng ký trước", 2026-12-02).

    uv run python -u -m tinix.industry.ablation

L0 nhãn yếu hiện tại · L1 luật tên "rõ" ghi đè · L2 bỏ tin luật lệch nhãn · L3 L0 bỏ tin out-of-fold lệch ·
L4 L1 bỏ tin out-of-fold lệch. Mỗi biến thể × {svm, hybrid}. Chấm trên test người gán (lần ba, post-hoc)
và dev nhãn yếu phần hai nguồn đồng ý. Mỗi hệ ghi một file experiments/runs/.
"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.svm import LinearSVC

from tinix.industry.title_rules import by_title_conf
from experiments.runlog import save_run
from tinix.industry.clf import ROOT, SEED, SNAPSHOT, SVM_C, TFIDF, load, sha
from tinix.industry.score_test import CHECK, CODES, GOLD, MANIFEST, macro_f1

B = 2000
CMD = "uv run python -u -m tinix.industry.ablation"
VARIANTS = {
    "L0": "nhãn yếu hiện tại (mức rõ)",
    "L1": "luật tên 'rõ' ghi đè nhãn ngành công ty",
    "L2": "L0, bỏ tin luật tên 'rõ' lệch nhãn",
    "L3": "L0, bỏ tin SVM out-of-fold 5 phần đoán khác nhãn",
    "L4": "L1, bỏ tin SVM out-of-fold 5 phần đoán khác nhãn",
}


def rules_of(titles) -> tuple[np.ndarray, np.ndarray]:
    r = [by_title_conf(t or "") for t in titles]
    return np.array([g or "" for g, _ in r]), np.array([c == "rõ" for _, c in r])


def main() -> None:
    t_all = time.time()
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    gold = pd.read_csv(GOLD, encoding="utf-8-sig", dtype=str).fillna("")
    gold["g"] = gold.nganh.str.strip().str.upper()
    gold = gold[gold.g.isin(CODES)].reset_index(drop=True)

    d = load()
    d["sid"] = d.id.astype(str)
    checked = set(pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).id)
    base = d[~d.sid.isin(checked) & (d.industry_conf == "rõ")]
    trd = base[base.year <= 2024].reset_index(drop=True)
    dv = base[(base.year >= 2025) & ~base.sid.isin(set(gold.id))].reset_index(drop=True)
    te = gold[["id", "g"]].merge(d.assign(id=d.sid), on="id", how="left")
    assert te.text.notna().all()
    stratum = {it["id"]: (it["weak"] if isinstance(it["weak"], str) else "(không)") for it in man["items"]}
    w = np.array([man["weights"][stratum[i]] for i in te.id])
    y = te.g.values
    n = len(y)

    t0 = time.time()
    r_tr, ok_tr = rules_of(trd.job_title)
    r_dv, ok_dv = rules_of(dv.job_title)
    r_te, ok_te = rules_of(te.job_title)
    y0 = trd.industry_code.to_numpy(dtype=object)
    y1 = np.where(ok_tr, r_tr, y0)
    y_dv_all = dv.industry_code.to_numpy(dtype=object)
    agree_dv = ok_dv & (r_dv == y_dv_all)
    print(
        f"train {len(trd):,} · luật rõ {ok_tr.sum():,} · lệch {(ok_tr & (r_tr != y0)).sum():,} ({time.time() - t0:.0f}s luật)"
    )
    print(f"dev phần đồng ý {agree_dv.sum():,} / {len(dv):,} · test {n}")

    t0 = time.time()
    vec = TfidfVectorizer(**TFIDF)
    Xtr = vec.fit_transform(trd.text)
    Xte, Xdv = vec.transform(te.text), vec.transform(dv.text[agree_dv])
    y_dv = y_dv_all[agree_dv]
    print(f"TF-IDF {Xtr.shape[1]:,} đặc trưng ({time.time() - t0:.0f}s)")

    cv = StratifiedKFold(5, shuffle=True, random_state=SEED)
    oof = {}
    for k, lab in (("L0", y0), ("L1", y1)):
        t0 = time.time()
        oof[k] = cross_val_predict(LinearSVC(C=SVM_C, random_state=SEED), Xtr, lab, cv=cv)
        print(f"out-of-fold {k}: lệch {(oof[k] != lab).mean():.1%} ({time.time() - t0:.0f}s)")

    labels = {"L0": y0, "L1": y1, "L2": y0, "L3": y0, "L4": y1}
    keep = {
        "L0": np.ones(len(trd), bool),
        "L1": np.ones(len(trd), bool),
        "L2": ~(ok_tr & (r_tr != y0)),
        "L3": oof["L0"] == y0,
        "L4": oof["L1"] == y1,
    }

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
        "train_years": [2022, 2024],
        "filter": "industry_conf == 'rõ', bỏ 100 tin kiem_luat_nganh_100",
        "tfidf": {k: list(v) if isinstance(v, tuple) else v for k, v in TFIDF.items()},
        "tfidf_fit": "một lần trên toàn bộ train, dùng chung mọi biến thể",
        "model": "LinearSVC",
        "C": SVM_C,
        "oof_cv": "StratifiedKFold(5, shuffle, seed 0)",
    }
    preds: dict[str, np.ndarray] = {}
    print("\n# Test người gán (lần chấm thứ ba, post-hoc) và dev phần đồng ý")
    print(f"  {'hệ':12} {'n_train':>8} {'macro-F1':>8} {'CI95':>18} {'acc':>6} {'acc_w':>6} {'dev-F1':>7}")
    for k, desc in VARIANTS.items():
        t0 = time.time()
        m = keep[k]
        svm = LinearSVC(C=SVM_C, random_state=SEED).fit(Xtr[m], labels[k][m])
        secs = time.time() - t0
        p_svm = svm.predict(Xte)
        dev_f1 = f1_score(y_dv, svm.predict(Xdv), labels=CODES, average="macro", zero_division=0)
        for inf, p in (("svm", p_svm), ("hybrid", np.where(ok_te, r_te, p_svm))):
            name = f"abl-{k}-{inf}"
            preds[name] = p
            ok = p == y
            met = {
                "f1_macro": macro_f1(y, p),
                "accuracy": float(ok.mean()),
                "accuracy_weighted": float((w * ok).sum() / w.sum()),
                "coverage": 1.0,
            }
            f1s = f1_score(y, p, labels=CODES, average=None, zero_division=0)
            met |= {f"f1_{c.lower()}": float(f) for c, f in zip(CODES, f1s)}
            c95 = {
                "f1_macro": ci(lambda ix, p=p: macro_f1(y[ix], p[ix])),
                "accuracy": ci(lambda ix, ok=ok: ok[ix].mean()),
            }
            save_run(
                task="IND",
                method=name,
                eval_set="nganh_test",
                split="test",
                metrics=met,
                ids=te.id.tolist(),
                command=CMD,
                seed=SEED,
                snapshot=SNAPSHOT,
                n_gold=n,
                ci95=c95,
                train={
                    **data_train,
                    "label_variant": k,
                    "label_desc": desc,
                    "inference": inf,
                    "n_items": int(m.sum()),
                    "dev_agree_f1_macro": round(float(dev_f1), 4),
                    "note": "ablation post-hoc, lần chấm test thứ ba",
                },
                baseline_of=None if k == "L0" else f"abl-L0-{inf}",
                runtime={"seconds": round(secs, 1)},
            )
            print(
                f"  {name:12} {int(m.sum()):8,} {met['f1_macro']:8.3f} {str(c95['f1_macro']):>18} "
                f"{met['accuracy']:6.3f} {met['accuracy_weighted']:6.3f} {dev_f1:7.3f}"
            )

    print("\n# Ghép cặp so với L0 cùng cách dự đoán: ΔF1 [CI95] · Δacc [CI95]")
    for inf in ("svm", "hybrid"):
        pb = preds[f"abl-L0-{inf}"]
        for k in ("L1", "L2", "L3", "L4"):
            pa = preds[f"abl-{k}-{inf}"]
            cf = ci(lambda ix, pa=pa, pb=pb: macro_f1(y[ix], pa[ix]) - macro_f1(y[ix], pb[ix]))
            ca = ci(lambda ix, pa=pa, pb=pb: (pa[ix] == y[ix]).mean() - (pb[ix] == y[ix]).mean())
            print(
                f"  {k}-{inf} − L0-{inf}: ΔF1 {macro_f1(y, pa) - macro_f1(y, pb):+.3f} {cf} · "
                f"Δacc {(pa == y).mean() - (pb == y).mean():+.3f} {ca}"
            )

    print("\n# F1 từng lớp (svm)")
    print("  lớp   n  " + " ".join(f"{k:>6}" for k in VARIANTS))
    for c in CODES:
        row = [f1_score(y, preds[f"abl-{k}-svm"], labels=[c], average="macro", zero_division=0) for k in VARIANTS]
        print(f"  {c:5} {int((y == c).sum()):3}  " + " ".join(f"{v:6.2f}" for v in row))
    print(f"\nTổng thời gian {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
