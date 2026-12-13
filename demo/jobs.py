"""Build a local, non-commercial Tinix search index. No job data in Git."""
import hashlib
import json
import os
import sqlite3
import urllib.request
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "tinix"
DB = ROOT / "demo.sqlite"
RAW = ROOT / "data.parquet"
URL = "https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions/resolve/679c3a17347ff6ce769d9bf510c122a087493cf6/data.parquet"
SHA = "4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834"


def cleaned():
    import pyarrow.parquet as pq

    ROOT.mkdir(parents=True, exist_ok=True)
    source = RAW if RAW.exists() else RAW.with_suffix(".part")
    if source != RAW:
        print("Downloading Tinix (293 MB)...", flush=True)
        urllib.request.urlretrieve(URL, source)
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA:
            raise ValueError("Unexpected Tinix snapshot. Check data/tinix/data.parquet.")
    if source != RAW:
        source.replace(RAW)
    print("Cleaning 606,878 postings...", flush=True)
    cols = ["id", "year", "job_title", "company_name", "location", "salary",
            "job_description", "requirements", "benefits"]
    parquet = pq.ParquetFile(RAW)
    exact, templates, keep = set(), {}, set()
    for batch in parquet.iter_batches(4096, columns=cols[:4]+cols[6:8]):
        for jid, year, title, company, desc, req in zip(*[a.to_pylist() for a in batch.columns]):
            d, r = norm(desc), norm(req)
            key = digest(norm(title), norm(company), d)
            if key in exact:
                continue
            exact.add(key)
            template = digest(d, r)
            if template in templates:
                old_year, old_id = templates[template]
                if year <= old_year and len(d) >= 100:
                    continue
                if year > old_year and len(d) >= 100:
                    keep.discard(old_id)
            templates[template] = year, jid
            if len(d.split()) >= 10 or len(r.split()) >= 5:
                keep.add(jid)
    print("Clean rows:", len(keep), flush=True)
    if len(keep) != 451940:
        raise ValueError("Cleaning count differs from tinix.clean")
    del exact, templates
    for batch in parquet.iter_batches(512, columns=cols):
        yield [row for row in zip(*[a.to_pylist() for a in batch.columns]) if row[0] in keep]


def norm(s):
    import unicodedata
    return " ".join(unicodedata.normalize("NFC", s or "").split())


def digest(*parts):
    return hashlib.sha256("|".join(parts).lower().encode()).digest()


def init():
    global catalog
    from service.skills import SkillCatalog
    catalog = SkillCatalog()


def extract(batch):
    from common.text import mask_pii
    from tinix.common import unflatten
    from tinix.benefits import benefit_sentences
    from service.index import first_evidence
    from service.preference import WISHES

    rows = []
    for jid, year, *texts in batch:
        title, company, city, salary, desc, req, benefits = [mask_pii(norm(s)) for s in texts]
        ids = sorted(set().union(*(catalog.skill_ids(unflatten(s)) for s in (title, desc, req))))
        evidence = {}
        if ids:
            evidence = first_evidence(benefit_sentences((jid, benefits))[2])
            evidence = {k: v for k, v in evidence.items() if k in WISHES}
        job = dict(id=str(jid), year=year, title=title, company=company or "—", city=city,
                   salary=salary, duties=desc, requirements=req, skills=ids, benefits=evidence)
        rows.append((str(jid), year, json.dumps(ids), ",".join(evidence), json.dumps(job, ensure_ascii=False)))
    return rows


def build():
    batches = cleaned()
    first = next(batches)
    import itertools
    tmp = DB.with_suffix(".building")
    db = sqlite3.connect(tmp)
    db.execute("DROP TABLE IF EXISTS jobs")
    db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, year INTEGER, skills TEXT, perks TEXT, payload TEXT)")
    total = 0
    with Pool(min(os.cpu_count() or 2, 6), initializer=init) as pool:
        for i, rows in enumerate(pool.imap_unordered(extract, itertools.chain([first], batches))):
            db.executemany("INSERT INTO jobs VALUES (?,?,?,?,?)", rows)
            total += len(rows)
            if i % 50 == 0:
                db.commit()
                print("Indexed", total, flush=True)
    if total != 451940:
        raise ValueError("Incomplete index")
    db.execute("CREATE TABLE candidates AS SELECT id,year,skills,perks FROM jobs WHERE skills!='[]' ORDER BY year DESC,id")
    db.commit()
    db.close()
    tmp.replace(DB)


if __name__ == "__main__":
    build()
