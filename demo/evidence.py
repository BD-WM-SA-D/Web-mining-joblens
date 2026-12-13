"""Add benefit evidence for jobs omitted from the original skill index."""
import json
import sqlite3
from multiprocessing import Pool
from demo.jobs import DB, RAW, norm

MORE = DB.with_name("evidence.sqlite")


def annotate(batch):
    from tinix.benefits import benefit_sentences
    from service.index import first_evidence
    from service.preference import WISHES
    from common.text import mask_pii
    rows = []
    for uid, raw in batch:
        spans = benefit_sentences((uid, mask_pii(norm(raw))))[2]
        ev = {k: v for k, v in first_evidence(spans).items() if k in WISHES}
        if ev:
            rows.append((str(uid), ",".join(ev), json.dumps(ev, ensure_ascii=False)))
    return rows


def build_more():
    import pyarrow.parquet as pq
    with sqlite3.connect(DB) as db:
        needed = {uid for uid, in db.execute("SELECT id FROM jobs WHERE skills='[]'")}

    def batches():
        for batch in pq.ParquetFile(RAW).iter_batches(1024, columns=["id", "benefits"]):
            yield [(i, s) for i, s in zip(*(v.to_pylist() for v in batch.columns)) if str(i) in needed]

    tmp = MORE.with_suffix(".building")
    db = sqlite3.connect(tmp)
    db.execute("DROP TABLE IF EXISTS evidence")
    db.execute("CREATE TABLE evidence(id TEXT PRIMARY KEY, perks TEXT, body TEXT)")
    with Pool(3) as pool:
        for rows in pool.imap_unordered(annotate, batches()):
            db.executemany("INSERT INTO evidence VALUES(?,?,?)", rows)
    db.commit()
    db.close()
    tmp.replace(MORE)


if __name__ == "__main__":
    build_more()
