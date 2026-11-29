"""Chỉ mục gợi ý cho mining-service: job_uid → tập skill_id, kèm nhóm đãi ngộ của tin, dựng từ snapshot tin crawl.

    uv run python -m service.index \\
        --jobs data/crawl/topcv/topcv_20261129.parquet data/crawl/itviec-jobs/itviec_20261129.parquet \\
        --benefits data/batch/job_benefits_topcv_20261129.parquet data/batch/job_benefits_itviec_20261129.parquet \\
        --out data/index/job_skills.json

- Kỹ năng (bản stub): trích bằng từ điển trên tiêu đề + mô tả + yêu cầu, cộng tag "Kỹ năng cần có" khớp từ điển.
  Sau này thay bằng silver.job_skills (WM2) khi có.
- Đãi ngộ (tùy chọn, `--benefits`): đầu ra của `batch.benefit_extractor`. Mỗi tin chỉ giữ **một** câu bằng chứng
  cho mỗi nhóm (câu đầu tiên trong mục quyền lợi), đủ để trả `matched_benefits`; không giữ văn bản tin nào khác.
  Câu đã được che email và số điện thoại khi trích. Sau này thay bằng silver.job_benefits.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from service.skills import SkillCatalog

TEXT_FIELDS = ("title", "description", "requirements_text")


def build(rows: list[dict], catalog: SkillCatalog) -> dict[str, list[str]]:
    index = {}
    for r in rows:
        ids = catalog.skill_ids("\n".join(str(r.get(f) or "") for f in TEXT_FIELDS))
        tags = r.get("skill_tags")
        for tag in [] if tags is None else tags:
            skill = catalog.lookup(str(tag).strip())
            if skill:
                ids.add(skill.skill_id)
        if ids:
            index[r["job_uid"]] = sorted(ids)
    return index


def first_evidence(rows: list[dict]) -> dict[str, dict[str, str]]:
    """Dòng của silver.job_benefits → job_uid → {nhóm → câu đầu tiên (theo field, sentence_index)}."""
    out: dict[str, dict[str, str]] = {}
    order = {"benefits": 0, "description": 1}
    for r in sorted(rows, key=lambda r: (r["job_uid"], order.get(r["field"], 9), r["sentence_index"])):
        out.setdefault(r["job_uid"], {}).setdefault(r["benefit_group"], r["sentence_text"])
    return out


def main() -> None:
    import pandas as pd

    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=Path, nargs="+", default=[Path("data/crawl/topcv/topcv_20261012.parquet")])
    ap.add_argument("--benefits", type=Path, nargs="*", default=[], help="đầu ra batch.benefit_extractor")
    ap.add_argument("--out", type=Path, default=Path("data/index/job_skills.json"))
    args = ap.parse_args()
    rows = pd.concat([pd.read_parquet(p) for p in args.jobs], ignore_index=True).drop_duplicates("job_uid")
    index = build(rows.to_dict("records"), SkillCatalog())
    payload: dict = {"snapshot": "+".join(p.stem for p in args.jobs), "jobs": index}
    if args.benefits:
        ben = pd.concat([pd.read_parquet(p) for p in args.benefits], ignore_index=True).to_dict("records")
        payload["benefits"] = {j: g for j, g in first_evidence(ben).items() if j in set(rows["job_uid"])}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    extra = f", {len(payload['benefits'])} tin có đãi ngộ" if "benefits" in payload else ""
    print(f"{len(index)}/{len(rows)} tin có kỹ năng{extra} → {args.out}")


if __name__ == "__main__":
    main()
