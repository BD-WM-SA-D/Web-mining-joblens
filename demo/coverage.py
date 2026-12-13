"""Consistent snapshots of the background WM2 job index."""
import sqlite3
import json
from contextlib import closing
from demo.census import INDEX, counts, PILOT


def snapshot(fingerprint, total):
    if not INDEX.exists():
        return None
    with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        meta = db.execute("SELECT sha,total,seed FROM meta").fetchone()
        if not meta or meta[:2] != (fingerprint,total):
            return None
        progress = counts(db)
        n = progress["n"]
        sample = counts(db, PILOT) if n >= PILOT else progress
        return dict(progress=progress, pilot=sample, total=total, complete=n==total,
                    seed=meta[2], sha256=meta[0])


def model_candidates(profile, year, years, fingerprint, total):
    """Retrieve from the neural index only. Never mix partial data into the main ranking."""
    with closing(sqlite3.connect(INDEX.as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("SELECT sha,total FROM meta").fetchone() != (fingerprint,total):
            raise ValueError("Archive mismatch")
        size = db.execute("SELECT count(*) FROM processed").fetchone()[0]
        by_job = {}
        for term in profile:
            for uid, in db.execute("SELECT id FROM postings WHERE term=?", (term,)):
                if uid in years and (not year or years[uid]==year):
                    by_job[uid] = by_job.get(uid,0)+1
        lengths = {}
        terms = {}
        for uid in by_job:
            data = json.loads(db.execute("SELECT terms FROM processed WHERE id=?", (uid,)).fetchone()[0])
            lengths[uid] = len(data)
            terms[uid] = data
        return by_job, lengths, terms, size
