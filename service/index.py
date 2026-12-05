"""Chỉ mục gợi ý cho mining-service, dựng từ tin Tinix: job_uid → tập skill_id, kèm nhóm đãi ngộ của tin.

    uv run python -m tinix.skills dict          # cần trước: kỹ năng từ điển cho mọi tin
    uv run python -m service.index              # mặc định tin năm 2026 (cùng tập ứng viên với bài gợi ý offline)
    uv run python -m service.index --year 2025 2026 --phobert

- Kỹ năng: đầu ra từ điển của `tinix.skills`. `--phobert` thêm các span PhoBERT (chỉ có cho tin thuộc mẫu đã chạy
  mô hình); span không có trong từ điển được gán `joblens:<slug>`.
- Đãi ngộ: chạy luật đãi ngộ trên mục quyền lợi của từng tin. Mỗi tin chỉ giữ **một** câu bằng chứng cho mỗi nhóm
  (câu đầu tiên), đủ để trả `matched_benefits`; không giữ văn bản tin nào khác. Câu đã được che email và SĐT.
- `job_uid` = `joblens_contracts.job_uid("tinix", id)`; `source_ids` giữ lại id Tinix để tra ngược khi demo.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path

from service.skills import SkillCatalog, slug


def build(skills_by_job: dict[str, Iterable[str]], catalog: SkillCatalog) -> dict[str, list[str]]:
    """job_uid → skill_id đã sắp xếp. Tên tra được trong từ điển thì về skill_id chuẩn; bỏ tin không có kỹ năng."""
    index = {}
    for uid, names in skills_by_job.items():
        ids = set()
        for name in names:
            skill = catalog.lookup(str(name).strip())
            ids.add(skill.skill_id if skill else f"joblens:{slug(str(name))}")
        if ids:
            index[uid] = sorted(ids)
    return index


def first_evidence(sentences: list[tuple[str, list[str]]]) -> dict[str, str]:
    """Các câu quyền lợi của một tin (câu, nhóm luật bắt được) → {nhóm → câu đầu tiên nói về nhóm đó}."""
    out: dict[str, str] = {}
    for text, groups in sentences:
        for g in groups:
            out.setdefault(g, text)
    return out


def main() -> None:
    from multiprocessing import Pool

    import pandas as pd
    from joblens_contracts import job_uid

    from tinix.benefits import benefit_sentences
    from tinix.common import load
    from tinix.skills import DICT_OUT, SPANS_OUT

    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, nargs="+", default=[2026])
    ap.add_argument("--phobert", action="store_true", help="thêm span PhoBERT (tin thuộc mẫu đã chạy mô hình)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", type=Path, default=Path("data/index/job_skills.json"))
    args = ap.parse_args()

    jobs = load(["benefits"])
    jobs = jobs[jobs["year"].isin(args.year)]
    ids = set(jobs["id"].tolist())
    names: dict[int, set[str]] = {}
    for r in pd.read_parquet(DICT_OUT).itertuples(index=False):
        if r.id in ids:
            names[r.id] = set(r.skills)
    if args.phobert:
        spans = pd.read_parquet(SPANS_OUT, columns=["job_id", "skill"])
        for jid, skill in zip(spans["job_id"], spans["skill"], strict=True):
            if jid in ids:
                names.setdefault(jid, set()).add(skill)
    uid = {i: job_uid("tinix", str(i)) for i in ids}
    index = build({uid[i]: s for i, s in names.items()}, SkillCatalog())

    tasks = [(int(i), str(b or "")) for i, b in zip(jobs["id"], jobs["benefits"], strict=True) if uid[i] in index]
    with Pool(args.workers) as pool:
        res = pool.map(benefit_sentences, tasks, chunksize=500)
    benefits = {uid[jid]: ev for jid, _, sents in res if (ev := first_evidence(sents))}

    payload = {
        "snapshot": f"tinix-{'+'.join(map(str, args.year))}" + ("-phobert" if args.phobert else ""),
        "jobs": index,
        "benefits": benefits,
        "source_ids": {uid[i]: i for i in names if uid[i] in index},
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"{len(index)}/{len(jobs)} tin có kỹ năng, {len(benefits)} tin có đãi ngộ → {args.out}")


if __name__ == "__main__":
    main()
