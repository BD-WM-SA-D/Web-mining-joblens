"""Cohen's κ cho nhãn đãi ngộ giữa hai người gán, tính riêng từng nhóm (nhị phân: có/không).

    uv run python -m annotation.kappa_dai_ngo --a <xuất người 1> --b <xuất người 2> [--overrides <file>]

Hai file là xuất JSON của Label Studio. Nhãn người 1 chỉ được gộp tên nhóm (xem remap_dai_ngo.MERGE),
KHÔNG áp sửa tay, để κ không bị tăng giả. Câu có trong file overrides đánh dấu "drop" (tiêu đề) bị bỏ.
Kết quả in ra màn hình; không ghi file nhãn.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from annotation.remap_dai_ngo import labels_of, merge


def load(path: Path, drop: set[str]) -> dict[str, set[str]]:
    out = {}
    for t in json.loads(path.read_text("utf-8")):
        tid = t["data"]["id"]
        if tid in drop or not [a for a in t["annotations"] if not a["was_cancelled"]]:
            continue
        out[tid] = set(merge(labels_of(t)[0]))
    return out


def kappa(a: list[bool], b: list[bool]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", type=Path, required=True)
    ap.add_argument("--b", type=Path, required=True)
    ap.add_argument("--overrides", type=Path)
    args = ap.parse_args()
    drop: set[str] = set()
    if args.overrides:
        ov = json.loads(args.overrides.read_text("utf-8"))
        drop = {k for k, v in ov.items() if v.get("drop")}
    a, b = load(args.a, drop), load(args.b, drop)
    ids = sorted(set(a) & set(b))
    groups = sorted(set().union(*a.values(), *b.values()))
    print(f"{len(ids)} câu chung")
    print(f"{'nhóm':22} {'A':>3} {'B':>3} {'cả hai':>6} {'κ':>6}")
    for g in groups:
        x, y = [g in a[i] for i in ids], [g in b[i] for i in ids]
        print(f"{g:22} {sum(x):3} {sum(y):3} {sum(p and q for p, q in zip(x, y)):6} {kappa(x, y):6.2f}")
    exact = sum(a[i] == b[i] for i in ids)
    print(f"khớp hoàn toàn cả bộ nhãn: {exact}/{len(ids)}")


if __name__ == "__main__":
    main()
