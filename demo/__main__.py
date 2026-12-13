"""Loopback-only Tinix demo. Fetch posting text only for displayed results."""
import argparse
import hashlib
import json
import os
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from demo.coverage import snapshot, model_candidates, INDEX
from demo.jobs import DB, build
from demo.engine import configure, extract, phrase
from demo.search import TEXT, build_text, lookup
from demo.evidence import MORE, build_more
from pydantic import Field
from service.preference import rerank

ROOT = Path(__file__).resolve().parent


def read_jobs(ids):
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        jobs = [json.loads(row[0]) for uid in ids
                if (row := db.execute("SELECT payload FROM jobs WHERE id=?", (uid,)).fetchone())]
    if MORE.exists():
        with closing(sqlite3.connect(MORE.as_uri() + "?mode=ro", uri=True)) as db:
            for j in jobs:
                if not j["skills"] and (ev := db.execute("SELECT body FROM evidence WHERE id=?", (j["id"],)).fetchone()):
                    j["benefits"] = json.loads(ev[0])
    return jobs


def create_app():
    chosen = configure()
    weights = chosen / "model.safetensors"
    if not weights.is_file():
        weights = chosen / "pytorch_model.bin"
    with weights.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    os.environ["JOBLENS_MINING_INDEX"] = str(ROOT / "unused-demo-index.json")
    from service import app as mining

    app = FastAPI()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    @app.post("/v1/skills:extract")
    def analyze(req: mining.ExtractRequest):
        return {"skills": extract(req.text, mining), "model_version": mining.MODEL_VERSION}

    class Search(mining.RecommendRequest):
        year: int | None = Field(default=None, ge=2022, le=2026)
        offset: int = Field(default=0, ge=0, le=500000)
        mode: str = Field(default="hybrid", pattern="^(hybrid|dictionary|wm2)$")

    inverted = defaultdict(set)
    lengths, perks, years = {}, {}, {}
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        total = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        for uid, year, skills, groups in db.execute("SELECT * FROM candidates"):
            ids = json.loads(skills)
            lengths[uid] = len(ids)
            years[uid] = year
            if groups:
                perks[uid] = dict.fromkeys(groups.split(","), [])
            for key in ids:
                inverted[key].add(uid)
        years.update(db.execute("SELECT id,year FROM jobs WHERE skills='[]'"))
    with closing(sqlite3.connect(MORE.as_uri() + "?mode=ro", uri=True)) as db:
        for uid, groups in db.execute("SELECT id,perks FROM evidence"):
            perks[uid] = dict.fromkeys(groups.split(","), [])
    catalog = mining.catalog
    labels = {s.skill_id: s.label for s in [*catalog.exact.values(), *catalog.folded.values()]
              if s.skill_id in inverted}

    @app.get("/health")
    def health():
        return {"snapshot": "tinix", "total": total, "searchable": len(lengths), "full_text": len(years), "model": chosen.name,
                "weights_sha256": fingerprint}

    @app.get("/coverage")
    def coverage():
        return snapshot(fingerprint, total) or {"total":total,"progress":{"n":0}}

    @app.get("/demo-data")
    def data():
        return {**health(), "labels": labels, "has_wm2": INDEX.exists() and bool(snapshot(fingerprint, total))}

    @app.post("/saved")
    def saved(ids: list[str]):
        return read_jobs(ids)

    @app.post("/v1/recommend")
    def recommend(req: Search):
        profile = set(req.skill_ids)
        wishes = req.preferred_benefits or []
        hits = defaultdict(int)
        phrases = {}
        extra = defaultdict(int)
        pool_size = total
        model_terms = {}
        sizes = lengths
        if req.mode == "wm2":
            hits, sizes, model_terms, pool_size = model_candidates(profile, req.year, years, fingerprint, total)
        for key in (profile if req.mode != "wm2" else ()):
            term = phrase(key)
            if term and req.mode == "hybrid":
                phrases[key] = lookup(term)
            for uid in phrases.get(key, inverted.get(key, ())):
                if uid not in years or (req.year and years[uid] != req.year):
                    continue
                hits[uid] += 1
                if term:
                    extra[uid] += 1
        base = {uid: m + m / (sizes.get(uid, 0) + extra.get(uid, 0)) / 10 for uid, m in hits.items()}
        scores = rerank(base, wishes, perks)

        def order(values):
            return sorted(values, key=lambda u: (-values[u], -years[u], u))

        positions = {u: i for i, u in enumerate(order(base), 1)}
        jobs = read_jobs(order(scores)[req.offset:req.offset+req.k])
        best = max(base.values(), default=1)
        items = []
        for j in jobs:
            uid = j["id"]
            if req.mode == "wm2":
                j["skills"] = sorted(model_terms[uid])
                j["surfaces"] = model_terms[uid]
            j["skills"].extend(key for key, ids in phrases.items() if uid in ids)
            skills = set(j["skills"])
            items.append(dict(job_uid=uid, score=scores[uid], original_rank=positions[uid],
                              original_score=base[uid] / best,
                              matched_skill_ids=sorted(profile & skills),
                              missing_skill_ids=sorted(skills - profile),
                              matched_benefits=[dict(benefit_group=w, evidence=j["benefits"][w])
                                                for w in wishes if w in j["benefits"]]))
        return {"pool_size": pool_size, "items": items, "jobs": jobs, "matches": len(base), "outside_dictionary": sum(u not in lengths for u in base)}

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="demo")
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not DB.exists():
        build()
    if not TEXT.exists():
        build_text()
    if not MORE.exists():
        build_more()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, access_log=False)
