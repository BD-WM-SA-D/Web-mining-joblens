"""Gán ngành chính thức cho toàn bộ tin Tinix bằng hệ chính L1-svm (chốt 2026-12-03 trên dev người gán,
xem experiments/results.md "Xác nhận nhãn L1 trên dev người gán – kết quả").

    uv run python -u -m tinix.industry.predict

- Train y như lúc đánh giá: tin 2022–2024 mức "rõ", bỏ 100 tin kiểm luật; nhãn = luật tên "rõ" ghi đè nhãn yếu;
  TF-IDF + LinearSVC C=0,3 trên mô tả + yêu cầu.
- Dự đoán cho mọi tin (kể cả tin không có nhãn yếu). Tin năm 2022–2024 nằm trong tập train nên dự đoán ở đó
  lạc quan hơn số đo trên dev; cột `in_train` đánh dấu các tin này.
- Không sửa data/tinix/industry.parquet (nhãn yếu, đã ghi mã băm trong các lần chạy cũ).

Ghi ra (đã gitignore, KHÔNG commit):
    data/tinix/industry_final.parquet   id, industry_code, industry_std, industry_score, industry_weak, industry_l1, in_train
    data/models/industry-l1-svm/        model.joblib + meta.json
"""

from __future__ import annotations

import json
import time

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from tinix.industry.title_rules import G
from tinix.industry.ablation import rules_of
from tinix.industry.clf import ROOT, SEED, SNAPSHOT, SVM_C, TFIDF, load, sha
from tinix.industry.score_test import CHECK

OUT = ROOT / "data/tinix/industry_final.parquet"
MODEL_DIR = ROOT / "data/models/industry-l1-svm"
DEV_RESULT = {"eval_set": "nganh_dev (150 tin người gán)", "f1_macro": 0.876, "accuracy": 0.913}


def main() -> None:
    t_all = time.time()
    d = load()
    d["sid"] = d.id.astype(str)
    checked = set(pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).id)
    tr_mask = (~d.sid.isin(checked) & (d.industry_conf == "rõ") & (d.year <= 2024)).to_numpy()
    trd = d[tr_mask]
    r_tr, ok_tr = rules_of(trd.job_title)
    y0 = trd.industry_code.to_numpy(dtype=object)
    y1 = np.where(ok_tr, r_tr, y0)
    print(f"train {len(trd):,} tin · đổi nhãn {(y1 != y0).sum():,}")

    t0 = time.time()
    model = make_pipeline(TfidfVectorizer(**TFIDF), LinearSVC(C=SVM_C, random_state=SEED))
    model.fit(trd.text, y1)
    t_fit = time.time() - t0
    print(f"train xong ({t_fit:.0f}s)")

    scores = model.decision_function(d.text)
    classes = model.classes_
    pred = classes[scores.argmax(1)]
    r_all, ok_all = rules_of(d.job_title)
    weak = d.industry_code.to_numpy(dtype=object)
    l1 = np.where(ok_all & (d.industry_conf == "rõ").to_numpy(), r_all, weak)
    out = pd.DataFrame(
        {
            "id": d.id,
            "industry_code": pred,
            "industry_std": [G[c] for c in pred],
            "industry_score": scores.max(1).round(4),
            "industry_weak": weak,
            "industry_l1": l1,
            "in_train": tr_mask,
        }
    )
    out.to_parquet(OUT, index=False)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_DIR / "model.joblib", compress=3)
    meta = {
        "name": "industry-l1-svm",
        "task": "phân loại ngành nghề 15 nhóm, cấp tin",
        "input": "job_description + ' \\n ' + requirements (không có tên công việc)",
        "labels": "luật tên 'rõ' ghi đè nhãn yếu (biến thể L1)",
        "snapshot": SNAPSHOT,
        "clean_sha256_16": sha(ROOT / "data/tinix/clean.parquet"),
        "industry_sha256_16": sha(ROOT / "data/tinix/industry.parquet"),
        "n_train": int(len(trd)),
        "train_years": [2022, 2024],
        "tfidf": {k: list(v) if isinstance(v, tuple) else v for k, v in TFIDF.items()},
        "model": "LinearSVC",
        "C": SVM_C,
        "seed": SEED,
        "sklearn": sklearn.__version__,
        "fit_seconds": round(t_fit, 1),
        "dev_result": DEV_RESULT,
        "date": time.strftime("%Y-%m-%d"),
    }
    (MODEL_DIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT.name} ({len(out):,} tin), model → {MODEL_DIR}")

    print("\n# Số tin theo ngành: nhãn yếu cũ → ngành chính thức (toàn bộ tin)")
    old = pd.Series(weak).fillna("(không)").value_counts()
    new = out.industry_code.value_counts()
    tab = pd.DataFrame({"cũ": old, "mới": new}).fillna(0).astype(int)
    tab["chênh"] = tab["mới"] - tab["cũ"]
    tab["%"] = (100 * tab["chênh"] / tab["cũ"].where(tab["cũ"] > 0)).round(1)
    print(tab.sort_values("mới", ascending=False).to_string())
    same = (out.industry_code == pd.Series(weak)).mean()
    print(f"\nTrùng nhãn yếu cũ: {same:.1%} · trùng nhãn L1: {(out.industry_code == pd.Series(l1)).mean():.1%}")
    print(f"Tổng thời gian {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
