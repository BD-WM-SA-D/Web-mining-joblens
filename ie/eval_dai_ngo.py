"""Chấm baseline từ khóa nhận diện nhóm đãi ngộ trên tập nhãn tự gán.

    uv run python -m ie.eval_dai_ngo --merged data/annotation/dai_ngo_main.merged.json \
        --split data/annotation/dai_ngo_main.split.json --side dev

--side test chỉ chạy khi đã chốt luật; chấm test một lần rồi không chỉnh luật nữa.
Báo cáo tách phần lấy ngẫu nhiên và phần lấy có chủ đích (phần sau làm lệch tần suất nhóm).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from annotation.split_dai_ngo import fingerprint
from ie.dai_ngo_rules import GROUPS, predict

MACRO_EXCLUDE = {"phuc_loi_khac"}  # quá ít câu để chấm riêng


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def score(rows: list[dict], preds: list[set[str]] | None = None) -> dict[str, tuple[float, float, float, int]]:
    if preds is None:
        preds = [predict(r["text"]) for r in rows]
    out = {}
    for g in GROUPS:
        gold = [g in r["labels"] for r in rows]
        pr = [g in p for p in preds]
        tp = sum(a and b for a, b in zip(gold, pr))
        fp = sum(b and not a for a, b in zip(gold, pr))
        fn = sum(a and not b for a, b in zip(gold, pr))
        out[g] = (*prf(tp, fp, fn), sum(gold))
    return out


def macro(s: dict, exclude: set[str] = MACRO_EXCLUDE) -> float:
    xs = [v[2] for g, v in s.items() if g not in exclude and v[3] > 0]
    return sum(xs) / len(xs) if xs else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--merged", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--side", choices=("dev", "test"), default="dev")
    ap.add_argument("--show-errors", action="store_true")
    a = ap.parse_args()
    rows = json.loads(a.merged.read_text("utf-8"))
    sp = json.loads(a.split.read_text("utf-8"))
    if fingerprint([r for r in rows if sp["side"][r["id"]] == "test"]) != sp["test_fingerprint"]:
        raise SystemExit("Nhãn tập test đã đổi so với lúc chia. Dừng.")
    part = [r for r in rows if sp["side"][r["id"]] == a.side]
    for name, sel in (
        ("tất cả", part),
        ("ngẫu nhiên", [r for r in part if r["sampling"] == "ngau_nhien"]),
    ):
        s = score(sel)
        print(f"\n[{a.side}] {name}: {len(sel)} câu, macro-F1 (bỏ nhóm ít câu) = {macro(s):.3f}")
        print(f"{'nhóm':22} {'P':>5} {'R':>5} {'F1':>5} {'n':>4}")
        for g, (p, r, f, n) in s.items():
            print(f"{g:22} {p:5.2f} {r:5.2f} {f:5.2f} {n:4d}")
    none_ok = sum((not predict(r["text"])) == (r["labels"] == ["khong_co"]) for r in part)
    print(f"\nđoán đúng 'có đãi ngộ hay không': {none_ok}/{len(part)}")
    if a.show_errors:
        for r in part:
            p = predict(r["text"])
            if p != set(r["labels"]) - {"khong_co"}:
                print(sorted(set(r["labels"])), "->", sorted(p), "|", r["text"][:100])


if __name__ == "__main__":
    main()
