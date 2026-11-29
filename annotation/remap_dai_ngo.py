"""Gộp nhóm đãi ngộ sau khi gán, giữ nguyên file xuất gốc.

    uv run python -m annotation.remap_dai_ngo --export data/annotation/dai_ngo_main.export.<ngày>.json \
        --manifest data/annotation/dai_ngo_main.manifest.json \
        --overrides data/annotation/dai_ngo_main.overrides.json --out data/annotation/dai_ngo_main.merged.json

Việc làm:
1. Gộp nhóm theo MERGE (nhóm cũ -> nhóm mới), bỏ trùng.
2. Áp sửa tay theo từng câu trong file overrides: {"<id câu>": {"labels": [...], "why": "..."}} hoặc
   {"<id câu>": {"drop": true, "why": "..."}} cho tiêu đề không đủ nghĩa (loại khỏi tập chấm).
Sửa tay áp TRƯỚC khi gộp, nên viết theo tên nhóm gốc. Ghi ra file mới; file overrides và file ra đều nằm trong
data/ (đã gitignore, KHÔNG commit vì là nhãn).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

MERGE = {
    "bao_hiem_suc_khoe": "bao_hiem",
    "review_luong": "luong",
    "lam_tu_xa": "can_bang_cuoc_song",
    "khong_ot": "can_bang_cuoc_song",
    "van_phong_an_uong": "phuc_loi_khac",
    "khac": "phuc_loi_khac",
}


def labels_of(task: dict) -> tuple[list[str], str | None]:
    anns = [a for a in task["annotations"] if not a["was_cancelled"]]
    choices: list[str] = []
    flag = None
    for x in anns[-1]["result"] if anns else []:
        if x["from_name"] == "dai_ngo":
            choices = list(x["value"]["choices"])
        elif x["from_name"] == "flag":
            flag = x["value"]["choices"][0]
    return choices, flag


def merge(labels: list[str]) -> list[str]:
    out: list[str] = []
    for g in labels:
        g = MERGE.get(g, g)
        if g not in out:
            out.append(g)
    return out


def build(export: list[dict], manifest: dict, overrides: dict) -> list[dict]:
    rows = []
    for t in export:
        tid = t["data"]["id"]
        labels, flag = labels_of(t)
        ov = overrides.get(tid, {})
        if ov.get("drop"):
            continue
        if "labels" in ov:
            labels = ov["labels"]
        rows.append(
            {
                "id": tid,
                "text": t["data"]["text"],
                "nguon": t["data"]["nguon"],
                "section": t["data"]["section"],
                "sampling": manifest["sampled_for"][tid],
                "labels": merge(labels),
                "labels_raw": labels,
                "flag": flag,
                "edited": tid in overrides,
            }
        )
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--overrides", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows = build(
        json.loads(a.export.read_text("utf-8")),
        json.loads(a.manifest.read_text("utf-8")),
        json.loads(a.overrides.read_text("utf-8")),
    )
    a.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    print(len(rows), "câu,", sum(r["edited"] for r in rows), "câu có sửa tay")


if __name__ == "__main__":
    main()
