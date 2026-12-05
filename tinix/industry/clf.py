"""Phân loại ngành (15 nhóm) từ mô tả + yêu cầu của tin Tinix. Nhãn yếu từ tinix.industry.weak_labels.

    uv run python -u -m tinix.industry.clf

- Chỉ dùng tin mức "rõ"; bỏ 100 tin người đã kiểm (để đối chiếu riêng).
- Chia theo thời gian: train 2022–2024, dev 2025–2026.
- Đầu vào KHÔNG có tên công việc (vì ~19% nhãn sinh từ tên công việc). Biến thể có tên chỉ để so độ rò rỉ.
- Điểm trên nhãn yếu chỉ là số dev, không phải kết quả test.
- Mỗi phương pháp ghi một file kết quả vào experiments/runs/ (task IND) kèm tham số, snapshot, thời gian chạy.
"""

from __future__ import annotations

import hashlib
import os
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

from tinix.industry.title_rules import G
from experiments.runlog import bootstrap_ci, save_run

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "data/tinix/clean.parquet"
IND = ROOT / "data/tinix/industry.parquet"
CHECK = ROOT / "data/tinix/kiem_luat_nganh_100.csv"
SNAPSHOT = "tinix_20261201"  # tải từ Hugging Face 2026-12-01T11:03:43Z (data/tinix/downloaded_at.txt)
SEED = 0
TFIDF = dict(ngram_range=(1, 2), min_df=3, max_features=300_000, sublinear_tf=True)
SVM_C = 0.3
NB_ALPHA = 0.3
BOOT = 200
CMD = "uv run python -u -m tinix.industry.clf"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def load() -> pd.DataFrame:
    c = pd.read_parquet(CLEAN, columns=["id", "job_title", "job_description", "requirements", "year"])
    d = c.merge(pd.read_parquet(IND), on="id")
    for k in ("job_title", "job_description", "requirements"):
        d[k] = d[k].fillna("")
    d["text"] = d.job_description + " \n " + d.requirements
    return d


def main() -> None:
    t_all = time.time()
    d = load()
    checked = pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).fillna("")
    held = d[d.id.astype(str).isin(set(checked.id))]
    d = d[~d.id.astype(str).isin(set(checked.id)) & (d.industry_conf == "rõ")]
    tr, dv = d[d.year <= 2024], d[d.year >= 2025]
    y_dv = dv.industry_code.values
    print(f"train {len(tr):,} (2022–2024) · dev {len(dv):,} (2025–2026) · lớp {tr.industry_code.nunique()}")

    data_info = {
        "snapshot": SNAPSHOT,
        "clean_sha256_16": sha(CLEAN),
        "industry_sha256_16": sha(IND),
        "filter": "industry_conf == 'rõ', bỏ 100 tin kiem_luat_nganh_100",
        "train_years": [2022, 2024],
        "n_items": len(tr),
        "label_src": tr.industry_src.value_counts().to_dict(),
        "class_counts": tr.industry_code.value_counts().to_dict(),
        "input": "job_description + requirements (không có tên công việc)",
    }
    hw = {"cpu": platform.processor(), "threads": os.cpu_count(), "note": "chạy CPU, 1 luồng"}

    def record(method: str, pred, seconds: float, params: dict, baseline_of: str | None = None) -> None:
        rep = classification_report(y_dv, pred, output_dict=True, zero_division=0)
        m = {"accuracy": accuracy_score(y_dv, pred), "f1_macro": f1_score(y_dv, pred, average="macro")}
        m |= {f"f1_{k.lower()}": rep[k]["f1-score"] for k in G if k in rep}
        ci = {}
        if method != "majority":
            n = len(y_dv)
            ci["f1_macro"] = bootstrap_ci(n, lambda ix: f1_score(y_dv[ix], pred[ix], average="macro"), b=BOOT)
            ci["accuracy"] = bootstrap_ci(n, lambda ix: float(np.mean(y_dv[ix] == pred[ix])), b=BOOT)
        p = save_run(
            task="IND",
            method=method,
            eval_set="tinix_2025_2026_weak",
            split="dev",
            metrics=m,
            ids=dv.id.astype(str).tolist(),
            command=CMD,
            seed=SEED,
            baseline_of=baseline_of,
            snapshot=SNAPSHOT,
            n_gold=0,
            ci95=ci,
            train={**data_info, "params": params},
            runtime={"seconds": round(seconds, 1), **hw},
        )
        print(f"  {method:22} acc {m['accuracy']:.3f}  macro-F1 {m['f1_macro']:.3f}  ({seconds:.0f}s) → {p.name}")

    print("\n# Dev, nhãn yếu (không phải test)")
    t0 = time.time()
    record(
        "majority",
        DummyClassifier().fit(tr.text, tr.industry_code).predict(dv.text),
        time.time() - t0,
        {"strategy": "prior"},
    )

    t0 = time.time()
    vec = TfidfVectorizer(**TFIDF)
    Xtr, Xdv = vec.fit_transform(tr.text), vec.transform(dv.text)
    t_vec = time.time() - t0
    print(f"  (TF-IDF {Xtr.shape[1]:,} đặc trưng, {t_vec:.0f}s)")
    feat = {"tfidf": {k: list(v) if isinstance(v, tuple) else v for k, v in TFIDF.items()}, "n_features": Xtr.shape[1]}

    t0 = time.time()
    pnb = ComplementNB(alpha=NB_ALPHA).fit(Xtr, tr.industry_code).predict(Xdv)
    record(
        "tfidf-cnb",
        pnb,
        t_vec + time.time() - t0,
        {**feat, "model": "ComplementNB", "alpha": NB_ALPHA},
        baseline_of="majority",
    )

    t0 = time.time()
    svm = LinearSVC(C=SVM_C, random_state=SEED).fit(Xtr, tr.industry_code)
    p = svm.predict(Xdv)
    record("tfidf-svm", p, t_vec + time.time() - t0, {**feat, "model": "LinearSVC", "C": SVM_C}, baseline_of="majority")

    print("\n  LinearSVC theo nguồn nhãn ở dev:")
    for s in ("nganh_tay", "ten_cv", "nganh_tu_khoa"):
        m = (dv.industry_src == s).values
        if m.sum():
            print(
                f"    {s:14} n={m.sum():>7,}  acc {accuracy_score(y_dv[m], p[m]):.3f}  "
                f"macro-F1 {f1_score(y_dv[m], p[m], average='macro'):.3f}"
            )
    print("\n  LinearSVC từng lớp (dev):")
    rep = classification_report(y_dv, p, output_dict=True, zero_division=0)
    for k in sorted(G, key=lambda k: -rep.get(k, {}).get("support", 0)):
        if k in rep:
            r = rep[k]
            print(
                f"    {k:5} P {r['precision']:.2f} R {r['recall']:.2f} F1 {r['f1-score']:.2f}  n={int(r['support']):,}"
            )

    # biến thể có tên công việc – chỉ để thấy mức rò rỉ từ luật tên
    t0 = time.time()
    vt = TfidfVectorizer(**TFIDF)
    Xt = vt.fit_transform(tr.job_title + " \n " + tr.text)
    pt = (
        LinearSVC(C=SVM_C, random_state=SEED)
        .fit(Xt, tr.industry_code)
        .predict(vt.transform(dv.job_title + " \n " + dv.text))
    )
    record(
        "tfidf-svm-title",
        pt,
        time.time() - t0,
        {
            **feat,
            "model": "LinearSVC",
            "C": SVM_C,
            "input": "job_title + job_description + requirements",
            "note": "chỉ để đo rò rỉ từ luật tên công việc",
        },
        baseline_of="tfidf-svm",
    )

    # 100 tin người đã kiểm (không phải test: luật đã được sửa theo chúng)
    truth = {
        r.id: (r.nganh_dung_neu_sai if r.dung_sai.strip().lower() == "s" else r.luat_xep_vao)
        for r in checked.itertuples()
    }
    inv = {v: k for k, v in G.items()}
    h = held.assign(truth=[inv.get(truth[str(x)]) for x in held.id])
    ph = svm.predict(vec.transform(h.text))
    yh = h.truth.values
    rule_ok = np.array([r.dung_sai.strip().lower() == "d" for r in checked.itertuples()])
    for method, ok, params in [
        ("title-rules", rule_ok, {"rules": "industry_title_rules trước khi sửa theo 100 tin", "checker": "Hoang Le"}),
        ("tfidf-svm", ph == yh, {"model": "LinearSVC", "C": SVM_C, "note": "cùng mô hình ở trên"}),
    ]:
        acc = float(ok.mean())
        save_run(
            task="IND",
            method=method,
            eval_set="kiem_luat_100",
            split="check",
            metrics={"accuracy": acc},
            ids=checked.id.tolist(),
            command=CMD,
            seed=SEED,
            snapshot=SNAPSHOT,
            n_gold=len(ok),
            ci95={"accuracy": bootstrap_ci(len(ok), lambda ix, o=ok: float(o[ix].mean()), b=2000)},
            train={"params": params, "sample": "100 tin ngẫu nhiên (seed 7) trong 9 ngành mơ hồ, đã khớp luật"},
        )
        print(f"  100 tin người kiểm – {method}: {int(ok.sum())}/{len(ok)}")
    print(f"\nTổng thời gian {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
