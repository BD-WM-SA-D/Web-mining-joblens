"""Resumable WM2 census. Each committed row is one complete Tinix posting."""
import hashlib
import json
import os
import random
import sqlite3
import time
from contextlib import closing
from functools import lru_cache

from demo.jobs import DB
from demo.engine import configure, phrase_key

INDEX = DB.with_name("wm2.sqlite")
SEED = 4868
STEP = 64
PILOT = 512


def counts(conn, limit=None):
    where = " WHERE pos < ?" if limit else ""
    args = (limit,) if limit else ()
    n, d, p, both, secs = conn.execute(
        "SELECT count(*),sum(d),sum(p),sum(d*p),sum(seconds) FROM processed"+where, args).fetchone()
    d, p, both = d or 0, p or 0, both or 0
    return dict(n=n, dictionary=d, phobert=p, both=both, added=p-both,
                lost=d-both, union=d+p-both, seconds=round(secs or 0, 2))


def main():
    os.environ.setdefault("JOBLENS_TORCH_THREADS", "3")
    from ie.skill_model import PhoBERT
    from tinix.skills import sentences_of, norm_span
    from service.skills import SkillCatalog
    path = configure()
    with (path/"model.safetensors").open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    catalog = SkillCatalog()
    model = PhoBERT(path)
    if model.device.type == "cuda":
        import torch
        budget = os.environ.setdefault("JOBLENS_BATCH_TOKENS", "768")
        print("CUDA", torch.cuda.get_device_name(), "batch tokens", budget, flush=True)
    model.tok.tokenize = lru_cache(maxsize=100000)(model.tok.tokenize)
    with closing(sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True)) as source, closing(sqlite3.connect(INDEX)) as out:
        out.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS meta(sha TEXT, total INTEGER, seed INTEGER, signature TEXT);
        CREATE TABLE IF NOT EXISTS processed(pos INTEGER PRIMARY KEY,id TEXT UNIQUE,d INT,p INT,seconds REAL,terms TEXT);
        CREATE TABLE IF NOT EXISTS postings(term TEXT,id TEXT,PRIMARY KEY(term,id)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS sentences(hash BLOB PRIMARY KEY,result TEXT) WITHOUT ROWID;
        """)
        ids = [r[0] for r in source.execute("SELECT id FROM jobs ORDER BY id")]
        signature = hashlib.sha256("\n".join(ids).encode()).hexdigest()
        meta = (sha,len(ids),SEED,signature)
        old = out.execute("SELECT * FROM meta").fetchone()
        if old and old != meta:
            raise ValueError("Checkpoint or archive changed; use a fresh WM2 index.")
        if not old:
            out.execute("INSERT INTO meta VALUES(?,?,?,?)", meta)
            out.commit()
        random.Random(SEED).shuffle(ids)
        first = out.execute("SELECT count(*) FROM processed").fetchone()[0]
        print("Starting", first, "of", len(ids), sha, flush=True)
        for start in range(first, len(ids), STEP):
            t = time.monotonic()
            jobs, texts, keys = [], {}, {}
            for uid in ids[start:start+STEP]:
                j = json.loads(source.execute("SELECT payload FROM jobs WHERE id=?", (uid,)).fetchone()[0])
                units = sentences_of(dict(id=uid,job_title=j["title"],job_description=j["duties"],requirements=j["requirements"]))
                hashes = []
                for u in units:
                    text = u["text"]
                    key = hashlib.sha256(text.encode()).digest()
                    texts[key] = text
                    hashes.append(key)
                jobs.append((uid, int(bool(j["skills"])), hashes))
            todo = []
            for key in texts:
                row = out.execute("SELECT result FROM sentences WHERE hash=?", (key,)).fetchone()
                if row:
                    keys[key] = json.loads(row[0])
                else:
                    todo.append(key)
            predictions = model.spans([texts[key] for key in todo])
            for key, spans in zip(todo, predictions, strict=True):
                result = {}
                for a,b in spans:
                    raw = texts[key][a:b]
                    label = norm_span(raw, catalog)
                    if not label:
                        continue
                    item = catalog.lookup(label)
                    term = item.skill_id if item else phrase_key(label)
                    result[term] = raw
                keys[key] = result
            elapsed = time.monotonic()-t
            with out:
                out.executemany("INSERT INTO sentences VALUES(?,?)",
                                ((k,json.dumps(keys[k],ensure_ascii=False)) for k in todo))
                for i,(uid,d,hashes) in enumerate(jobs):
                    terms = {k:v for h in hashes for k,v in keys[h].items()}
                    out.execute("INSERT INTO processed VALUES(?,?,?,?,?,?)",
                                (start+i,uid,d,int(bool(terms)),elapsed/len(jobs),json.dumps(terms,ensure_ascii=False)))
                    out.executemany("INSERT INTO postings VALUES(?,?)", ((term,uid) for term in terms))
            done = start+len(jobs)
            if done <= first + 4 * STEP or done <= 1024 or done % 1024 == 0 or done == len(ids):
                print(json.dumps(counts(out)), flush=True)
        print("COMPLETE", flush=True)


if __name__ == "__main__":
    main()
