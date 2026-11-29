"""Image `benefit-extractor`: silver.job_postings → silver.job_benefits (overwrite_partition).

    # chạy một mình trên snapshot cục bộ
    uv run python -m batch.benefit_extractor --input-file data/crawl/topcv/topcv_20261129.parquet \\
        --output-file data/batch/job_benefits_topcv.parquet --run-id local-1
    # như Airflow gọi (ADR 0001 D3)
    python -m batch.benefit_extractor --input-table silver.job_postings --input-snapshot <id> \\
        --output-table silver.job_benefits --run-id <airflow-run-id> --sources topcv,itviec

Mặc định chỉ đọc trường `benefits` (quyền lợi). `--fields benefits,description` đọc thêm mô tả, nhưng trên dev
luật chỉ đúng 65% số lần gắn nhãn ở câu mô tả (so với 89% ở câu quyền lợi), và mô tả ITviec lặp lại nguyên văn
khoảng một phần tư số câu quyền lợi; câu mô tả trùng nguyên văn câu quyền lợi của cùng tin bị bỏ.
Tách câu đúng như lúc rút mẫu gán nhãn (bỏ tiêu đề và câu cụt, chỉ số câu giữ theo thứ tự tách), che email và
số điện thoại, rồi áp luật từ khóa nhận diện nhóm đãi ngộ (`ie/dai_ngo_rules.py`). Mỗi dòng ra là một nhóm đãi
ngộ trong một câu; câu không có nhóm nào thì không ghi.

Dùng luật thay vì PhoBERT vì trên tập test tự gán hai cách cho macro-F1 ngang nhau, còn luật không cần torch
và chạy trong vài giây. Vì vậy `--stub` cho cùng kết quả, chỉ khác `extractor_version`. Confidence ghi 1.0 theo
contract (luật không cho xác suất).
"""

from __future__ import annotations

import argparse

from annotation.sample_dai_ngo_batch import is_fragment, mask_pii, split_sentences
from batch.tables import add_io_args, load_input, nothing_to_do, save_output, version
from ie.dai_ngo_rules import predict

FIELDS = ("benefits", "description")
DEFAULT_FIELDS = ("benefits",)
CONFIDENCE = 1.0
INPUT_COLUMNS = ("job_uid", "benefits", "description")


def job_rows(job: dict, ver: str, run: str, fields: tuple[str, ...] = DEFAULT_FIELDS) -> list[dict]:
    out = []
    benefit_sents = {s.strip().lower() for s in split_sentences(job.get("benefits"))}
    for field in fields:
        for i, sent in enumerate(split_sentences(job.get(field))):
            if is_fragment(sent):
                continue
            if field != "benefits" and sent.strip().lower() in benefit_sents:
                continue  # câu quyền lợi lặp lại trong mô tả: chỉ tính một lần
            text = mask_pii(sent)
            for group in sorted(predict(text)):
                out.append(
                    {
                        "job_uid": job["job_uid"],
                        "benefit_group": group,
                        "field": field,
                        "sentence_index": i,
                        "sentence_text": text,
                        "confidence": CONFIDENCE,
                        "extractor_version": ver,
                        "run_id": run,
                    }
                )
    return out


def extract(jobs: list[dict], stub: bool, run_id: str, fields: tuple[str, ...] = DEFAULT_FIELDS) -> list[dict]:
    ver = version(stub)
    return [r for job in jobs for r in job_rows(job, ver, run_id, fields)]


def parse_fields(value: str) -> tuple[str, ...]:
    fields = tuple(f.strip() for f in value.split(",") if f.strip())
    bad = set(fields) - set(FIELDS)
    if bad or not fields:
        raise SystemExit(f"--fields chỉ nhận {', '.join(FIELDS)}; nhận được {value!r}")
    return fields


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    add_io_args(ap, "silver.job_benefits")
    ap.add_argument("--fields", default=",".join(DEFAULT_FIELDS), help="trường đọc, ngăn bằng dấu phẩy")
    args = ap.parse_args()
    fields = parse_fields(args.fields)
    jobs = load_input(args, INPUT_COLUMNS)
    if nothing_to_do(jobs):
        return
    rows = extract(jobs, args.stub, args.run_id, fields)
    with_any = len({r["job_uid"] for r in rows})
    print(f"{len(jobs)} tin → {len(rows)} dòng đãi ngộ, {with_any} tin có ít nhất một nhóm", flush=True)
    save_output(rows, args, key="job_uid")


if __name__ == "__main__":
    main()
