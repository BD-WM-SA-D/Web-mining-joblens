"""Cohen's κ cho nhãn ngành nghề giữa hai người gán (một nhãn mỗi tin, 17 mã gồm `khac` và `?`).

    uv run python -m annotation.kappa_nganh [--annotators "Hoang Le" "<người 2>"]

So file gán chính (data/annotation/nganh_test.csv) với file gán đôi (nganh_test.kappa.csv) trên các tin chung.
In κ, tỉ lệ trùng, CI95 bootstrap theo tin và các cặp lệch; ghi một file kết quả (task KAPPA) vào experiments/runs/.
Không sửa nhãn nào: nhãn chính thức vẫn là của người gán chính.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

from experiments.runlog import save_run

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "data/annotation/nganh_test.csv"
B = ROOT / "data/annotation/nganh_test.kappa.csv"


def read(p: Path) -> pd.Series:
    d = pd.read_csv(p, encoding="utf-8-sig", dtype=str).fillna("")
    return d.set_index("id").nganh.str.strip().str.lower()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotators", nargs=2, default=["Hoang Le", "<người kiểm tra>"])
    ap.add_argument("--boot", type=int, default=2000)
    args = ap.parse_args()
    a, b = read(A), read(B)
    ids = [i for i in b.index if b[i] and i in a.index]
    ya, yb = a[ids].values, b[ids].values
    n = len(ids)
    k = cohen_kappa_score(ya, yb)
    agree = float((ya == yb).mean())
    rng = np.random.default_rng(0)
    vals = []
    for _ in range(args.boot):
        ix = rng.integers(0, n, n)
        if len(set(ya[ix]) | set(yb[ix])) > 1:
            vals.append(cohen_kappa_score(ya[ix], yb[ix]))
    vals.sort()
    ci = [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)]
    print(f"{n} tin gán đôi · trùng {int((ya == yb).sum())}/{n} ({agree:.0%}) · κ {k:.3f} CI95 {ci}")
    diff = Counter((x, y) for x, y in zip(ya, yb) if x != y)
    print("cặp lệch (người 1 → người 2):", ", ".join(f"{x}→{y} ×{c}" for (x, y), c in diff.most_common()) or "không")
    p = save_run(
        task="KAPPA",
        method="cohen",
        eval_set="nganh_test_kappa",
        split="test",
        metrics={"kappa": k},
        ids=ids,
        command="uv run python -m annotation.kappa_nganh",
        n_gold=n,
        ci95={"kappa": ci},
        train={"annotators": args.annotators, "agreement": round(agree, 4), "labels": "17 mã ngành"},
    )
    print("→", p.name)


if __name__ == "__main__":
    main()
