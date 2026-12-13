"""Loopback-only Tinix demo. Fetch posting text only for displayed results."""
import argparse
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

from demo.jobs import DB, build
from service.preference import rerank

ROOT = Path(__file__).resolve().parent


def read_jobs(ids):
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        return [json.loads(row[0]) for uid in ids
                if (row := db.execute("SELECT payload FROM jobs WHERE id=?", (uid,)).fetchone())]


def create_app():
    os.environ.pop("JOBLENS_MINING_SKILL_MODEL", None)
    os.environ["JOBLENS_MINING_INDEX"] = str(ROOT / "unused-demo-index.json")
    from service import app as mining

    app = FastAPI()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    app.post("/v1/skills:extract")(mining.extract)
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
    catalog = mining.catalog
    labels = {s.skill_id: s.label for s in [*catalog.exact.values(), *catalog.folded.values()]
              if s.skill_id in inverted}

    @app.get("/health")
    def health():
        return {"snapshot": "tinix", "total": total, "searchable": len(lengths)}

    @app.get("/demo-data")
    def data():
        return {**health(), "labels": labels}

    @app.post("/saved")
    def saved(ids: list[str]):
        return read_jobs(ids)

    @app.post("/v1/recommend")
    def recommend(req: mining.RecommendRequest):
        profile = set(req.skill_ids)
        wishes = req.preferred_benefits or []
        hits = defaultdict(int)
        for key in profile:
            for uid in inverted.get(key, ()):
                hits[uid] += 1
        base = {uid: m + m / lengths[uid] / 10 for uid, m in hits.items()}
        scores = rerank(base, wishes, perks)

        def order(values):
            return sorted(values, key=lambda u: (-values[u], -years[u], u))

        positions = {u: i for i, u in enumerate(order(base), 1)}
        jobs = read_jobs(order(scores)[:req.k])
        best = max(base.values(), default=1)
        items = []
        for j in jobs:
            uid = j["id"]
            skills = set(j["skills"])
            items.append(dict(job_uid=uid, score=scores[uid], original_rank=positions[uid],
                              original_score=base[uid] / best,
                              matched_skill_ids=sorted(profile & skills),
                              missing_skill_ids=sorted(skills - profile),
                              matched_benefits=[dict(benefit_group=w, evidence=j["benefits"][w])
                                                for w in wishes if w in j["benefits"]]))
        return {"items": items, "jobs": jobs, "matches": len(base)}

    app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="demo")
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not DB.exists():
        build()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, access_log=False)
