"""Rút mẫu câu từ tin đã crawl để gán nhãn đãi ngộ (đợt thử và tập chính).

Đợt thử (ngẫu nhiên hoàn toàn):
    uv run python -m annotation.sample_dai_ngo_batch --sentences 50 --batch dai_ngo_trial

Tập chính (một phần ngẫu nhiên, một phần lấy có chủ đích cho nhóm hiếm), loại các tin đã dùng ở đợt thử:
    uv run python -m annotation.sample_dai_ngo_batch --sentences 600 --targeted-per-group 36 \
        --batch dai_ngo_main --exclude data/annotation/dai_ngo_trial.manifest.json \
        data/annotation/dai_ngo_trial2.manifest.json

Ghi ra data/annotation/ (đã gitignore, KHÔNG commit):
    <batch>.labelstudio.json        nhập vào Label Studio (cấu hình nhãn: annotation/label_studio_dai_ngo.xml)
    <batch>.kappa.labelstudio.json  chỉ có khi lấy tập chính: khoảng 10% câu ngẫu nhiên cho người gán thứ hai
    <batch>.manifest.json           seed, số câu, tin đã rút, và mỗi câu được rút ngẫu nhiên hay cho nhóm nào

Câu lấy từ mục quyền lợi (phần lớn, vì đây là nơi đãi ngộ được nêu) và mục mô tả (một phần nhỏ, làm ví dụ
phủ định). Bỏ mục yêu cầu và các tiêu đề, câu cụt. Số câu mỗi tin bị giới hạn để một tin dài không chiếm phần
lớn mẫu. Không gợi ý sẵn nhãn nào: câu rút có chủ đích chỉ được chọn bằng từ khóa, còn người gán không thấy
từ khóa hay lý do chọn (chỉ ghi trong manifest). Phần rút có chủ đích khiến tần suất nhóm trong tập này không
phản ánh dữ liệu thật; báo cáo phải tách hai phần.
Dữ liệu chỉ đọc và ghi trên máy, không gửi ra ngoài.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections.abc import Callable
from pathlib import Path

from annotation.sample_skill_batch import mask_pii, split_sentences
from common.io import read_jsonl

ROOT = Path(__file__).resolve().parents[1]
CRAWL_GLOBS = ("data/crawl/topcv/*/jobs.jsonl", "data/crawl/itviec-jobs/*/jobs.jsonl")
OUT_DIR = ROOT / "data" / "annotation"
SECTIONS = {"benefits": "ben", "description": "desc"}
# Tỉ lệ câu theo mục: đãi ngộ nằm chủ yếu ở mục quyền lợi.
SHARE = {"ben": 0.8, "desc": 0.2}
TARGET_SHARE = {"ben": 0.85, "desc": 0.15}
# Từ khóa chỉ dùng để CHỌN câu cho nhóm hiếm, không phải nhãn.
KEYWORDS = {
    "lam_tu_xa": r"remote|hybrid|work from home|wfh|làm (việc )?(từ xa|tại nhà)|linh hoạt|flexible",
    "khong_ot": r"\bot\b|overtime|tăng ca|làm thêm giờ|thứ (7|bảy)|\bt7\b|cuối tuần|weekend|work.?life|5 ngày",
    "thiet_bi": r"laptop|macbook|màn hình|monitor|thiết bị|equipment|máy tính|trang bị|device",
    "thang_tien": r"thăng tiến|thăng chức|lộ trình|career|promotion|growth|cơ hội phát triển",
    "luong": r"lương|thu nhập|salary|income|thỏa thuận|negotiable|compensation",
}


def is_fragment(sent: str) -> bool:
    """Tiêu đề mục hoặc câu cụt: kết thúc bằng dấu hai chấm, hoặc ngắn mà gần như mọi chữ đều viết hoa đầu."""
    s = sent.strip()
    if s.endswith((":", "?")):
        return True
    if not re.search(r"[^\W\d_]{3,}", s):  # không có chữ nào dài từ 3 ký tự: chỉ giờ giấc, số, ký hiệu
        return True
    if re.fullmatch(r"[\w\s.:–-]*\d{1,2}[h:]\d{0,2}\s*[–-]\s*\d{1,2}[h:]\d{0,2}[\w\s.]*", s):  # "Chiều 13h00 – 17h00"
        return True
    words = s.split()
    caps = sum(w[:1].isupper() for w in words)
    return len(words) <= 6 and caps / len(words) >= 0.75 and not s.endswith((".", ";"))


def load_postings() -> list[dict]:
    """Đọc mọi lần crawl, giữ bản mới nhất của mỗi tin (theo nguồn và mã tin)."""
    latest: dict[tuple[str, str], dict] = {}
    for pattern in CRAWL_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            for rec in read_jsonl(path):
                key = (rec["source"], str(rec["source_job_id"]))
                if key not in latest or rec["crawl_ts"] > latest[key]["crawl_ts"]:
                    latest[key] = rec
    return list(latest.values())


def sentences_of(rec: dict) -> list[tuple[str, int, str]]:
    payload = rec["payload"]
    out = []
    for col, tag in SECTIONS.items():
        for i, sent in enumerate(split_sentences(payload.get(col))):
            if not is_fragment(sent):
                out.append((tag, i, sent))
    return out


def sample(
    postings: list[dict],
    target: int,
    seed: int,
    exclude: set[str],
    per_posting: int,
    shares: dict[str, float] = SHARE,
    keep: Callable[[str], bool] | None = None,
    used: set[str] | None = None,
) -> list[dict]:
    """Rút luân phiên giữa các nguồn để mỗi nguồn có phần như nhau, mỗi mục theo tỉ lệ `shares`.

    keep: chỉ lấy câu thỏa điều kiện. used: id câu đã rút ở bước trước (không rút lại, được cập nhật tại chỗ).
    """
    rng = random.Random(seed)
    used = used if used is not None else set()
    quota = {tag: round(target * share) for tag, share in shares.items()}
    quota["ben"] += target - sum(quota.values())
    by_source: dict[str, list[dict]] = {}
    for rec in postings:
        if rec["content_hash"] not in exclude:
            by_source.setdefault(rec["source"], []).append(rec)
    for recs in by_source.values():
        rng.shuffle(recs)
    queues = [by_source[s] for s in sorted(by_source)]

    tasks: list[dict] = []
    taken = {tag: 0 for tag in shares}
    while any(queues) and len(tasks) < target:
        for queue in queues:
            if not queue or len(tasks) >= target:
                continue
            rec = queue.pop()
            uid = f"{rec['source']}-{rec['source_job_id']}"
            cands = [
                c
                for c in sentences_of(rec)
                if taken[c[0]] < quota[c[0]] and f"{uid}-{c[0]}{c[1]:02d}" not in used and (keep is None or keep(c[2]))
            ]
            rng.shuffle(cands)
            for tag, i, sent in cands[:per_posting]:
                if len(tasks) >= target:
                    break
                taken[tag] += 1
                tid = f"{uid}-{tag}{i:02d}"
                used.add(tid)
                tasks.append(
                    {
                        "id": tid,
                        "job_uid": uid,
                        "content_hash": rec["content_hash"],
                        # Không đặt tên "source": Label Studio dùng nó như biến đặc biệt, hiện cả JSON của task.
                        "nguon": rec["source"],
                        "section": tag,
                        "text": mask_pii(sent),
                    }
                )
    return tasks


def to_ls(tasks: list[dict]) -> str:
    rows = [{"data": {k: v for k, v in t.items() if k != "content_hash"}} for t in tasks]
    return json.dumps(rows, ensure_ascii=False, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentences", type=int, default=50, help="tổng số câu, gồm cả phần rút có chủ đích")
    ap.add_argument("--seed", type=int, default=20261127)
    ap.add_argument("--batch", default="dai_ngo_trial")
    ap.add_argument("--per-posting", type=int, default=2, help="tối đa N câu mỗi tin, mỗi lần rút")
    ap.add_argument("--targeted-per-group", type=int, default=0, help="số câu rút có chủ đích cho mỗi nhóm hiếm")
    ap.add_argument("--kappa-share", type=float, default=0.1, help="tỉ lệ câu ngẫu nhiên cho người gán thứ hai")
    ap.add_argument("--exclude", type=Path, nargs="*", default=[], help="manifest các đợt trước")
    args = ap.parse_args()

    exclude: set[str] = set()
    for m in args.exclude:
        exclude |= set(json.loads(m.read_text("utf-8"))["content_hashes"])
    postings = load_postings()

    used: set[str] = set()
    targeted: list[dict] = []
    reason: dict[str, str] = {}
    shortfall: dict[str, int] = {}
    for k, (group, pattern) in enumerate(KEYWORDS.items() if args.targeted_per_group else []):
        rx = re.compile(pattern, re.IGNORECASE)
        got = sample(
            postings,
            args.targeted_per_group,
            args.seed + 1 + k,
            exclude,
            args.per_posting,
            TARGET_SHARE,
            keep=lambda s, rx=rx: bool(rx.search(s)),
            used=used,
        )
        for t in got:
            reason[t["id"]] = group
        shortfall[group] = args.targeted_per_group - len(got)
        targeted += got

    n_random = args.sentences - len(targeted)
    random_part = sample(postings, n_random, args.seed, exclude, args.per_posting, used=used)
    for t in random_part:
        reason[t["id"]] = "ngau_nhien"
    tasks = random_part + targeted
    random.Random(args.seed).shuffle(tasks)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{args.batch}.labelstudio.json").write_text(to_ls(tasks), "utf-8")

    kappa_ids: list[str] = []
    if args.targeted_per_group:
        rng = random.Random(args.seed + 99)
        pool = sorted(t["id"] for t in random_part)
        kappa_ids = sorted(rng.sample(pool, round(len(tasks) * args.kappa_share)))
        kappa_tasks = [t for t in tasks if t["id"] in set(kappa_ids)]
        (OUT_DIR / f"{args.batch}.kappa.labelstudio.json").write_text(to_ls(kappa_tasks), "utf-8")

    manifest = {
        "batch": args.batch,
        "seed": args.seed,
        "per_posting": args.per_posting,
        "sentences": len(tasks),
        "postings": len({t["job_uid"] for t in tasks}),
        "by_source": {s: sum(t["nguon"] == s for t in tasks) for s in sorted({t["nguon"] for t in tasks})},
        "by_section": {s: sum(t["section"] == s for t in tasks) for s in SHARE},
        "by_sampling": {r: sum(v == r for v in reason.values()) for r in sorted(set(reason.values()))},
        "targeted_shortfall": shortfall,
        "kappa_ids": kappa_ids,
        "sampled_for": reason,
        "content_hashes": sorted({t["content_hash"] for t in tasks}),
    }
    (OUT_DIR / f"{args.batch}.manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    brief = {k: v for k, v in manifest.items() if k not in ("content_hashes", "sampled_for", "kappa_ids")}
    print(brief, "kappa:", len(kappa_ids))


if __name__ == "__main__":
    main()
