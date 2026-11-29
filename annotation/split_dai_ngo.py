"""Chia tập nhãn đãi ngộ thành dev và test theo từng tin (câu cùng một tin luôn cùng phía).

    uv run python -m annotation.split_dai_ngo --merged data/annotation/dai_ngo_main.merged.json \
        --out data/annotation/dai_ngo_main.split.json

Phía của mỗi tin được quyết định bằng mã băm của mã tin cộng muối cố định, nên chia lại luôn ra cùng kết quả
và không phụ thuộc thứ tự câu. File ra ghi cả mã băm của danh sách id test để phát hiện sửa sau khi đã chấm.
File nằm trong data/ (đã gitignore).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

SALT = "dai_ngo_v1_split"
TEST_PERCENT = 40


def side_of(job_uid: str) -> str:
    h = int(hashlib.sha1(f"{SALT}:{job_uid}".encode()).hexdigest(), 16) % 100
    return "test" if h < TEST_PERCENT else "dev"


def fingerprint(rows: list[dict]) -> str:
    """Mã băm của (id, nhãn) các câu test: đổi nhãn hay đổi tập đều làm mã này đổi."""
    payload = json.dumps([(r["id"], sorted(r["labels"])) for r in sorted(rows, key=lambda r: r["id"])])
    return hashlib.sha256(payload.encode()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--merged", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows = json.loads(a.merged.read_text("utf-8"))
    side = {r["id"]: side_of(r["id"].rsplit("-", 1)[0]) for r in rows}
    test = [r for r in rows if side[r["id"]] == "test"]
    a.out.write_text(
        json.dumps({"side": side, "test_fingerprint": fingerprint(test)}, ensure_ascii=False, indent=1), "utf-8"
    )
    for s in ("dev", "test"):
        part = [r for r in rows if side[r["id"]] == s]
        print(
            s,
            len(part),
            "câu,",
            len({r["id"].rsplit("-", 1)[0] for r in part}),
            "tin,",
            dict(Counter(r["nguon"] for r in part)),
        )
        print("  ", dict(Counter(g for r in part for g in r["labels"]).most_common()))


if __name__ == "__main__":
    main()
