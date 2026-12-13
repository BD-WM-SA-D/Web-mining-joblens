"""Paired candidate retrieval and benefit-ranking checks on the local Tinix archive."""
import json
import random
import sqlite3
import statistics
import time
from collections import defaultdict
from demo.jobs import DB
from service.preference import WISHES, rerank

OUT = DB.with_name("architecture-ablation.json")


def main():
    rng = random.Random(4868)
    skills, years, perks = {}, {}, {}
    inverted = defaultdict(set)
    with sqlite3.connect(DB) as db:
        for uid, year, raw, groups in db.execute("SELECT * FROM candidates ORDER BY id"):
            skills[uid] = frozenset(json.loads(raw))
            years[uid] = year
            perks[uid] = dict.fromkeys(groups.split(","), [])
            for term in skills[uid]:
                inverted[term].add(uid)
    eligible = sorted(uid for uid,s in skills.items() if len(s) >= 2)
    profiles = []
    for uid in rng.sample(eligible, 200):
        profile = sorted(rng.sample(sorted(skills[uid]), 2))
        if profile not in profiles:
            profiles.append(profile)
        if len(profiles) == 30:
            break

    def scan(q):
        return {j:len(q & terms) for j,terms in skills.items() if not q.isdisjoint(terms)}

    def index(q):
        hits = defaultdict(int)
        for term in q:
            for uid in inverted[term]:
                hits[uid] += 1
        return hits

    def top(scores):
        return sorted(scores, key=lambda u:(-scores[u],-years[u],u))[:10]

    data = []
    for profile in profiles:
        q = set(profile)
        vals = {"scan":[], "index":[]}
        a,b = scan(q),index(q)
        assert a == b
        for i in range(6):
            for fn in ([scan,index] if i%2 else [index,scan]):
                start = time.perf_counter()
                hits = fn(q)
                ms = (time.perf_counter()-start)*1000
                assert hits == a
                vals[fn.__name__].append(ms)
        raw = {uid:m+0.1*m/len(skills[uid]) for uid,m in a.items()}
        before = top(raw)
        cases = {}
        for wish in WISHES:
            scores = rerank(raw,[wish],perks)
            after = top(scores)
            assert set(scores)==set(raw)
            def measure(ids):
                return {"benefit":sum(wish in perks[j] for j in ids)/len(ids),
                        "both_skills":sum(a[j]==2 for j in ids)/len(ids)}
            cases[wish] = dict(before=measure(before),after=measure(after),
                               changed=len(set(before)-set(after)))
        data.append(dict(profile=profile,matched=len(a),equal=(a==b),cases=cases,
                         scan_ms=statistics.median(vals["scan"]),index_ms=statistics.median(vals["index"])))
    cases = [c for d in data for c in d["cases"].values()]
    summary = {k:round(statistics.median(d[k] for d in data),3) for k in ("scan_ms","index_ms")}
    summary.update({side+"_"+k: round(statistics.mean(c[side][k] for c in cases),5)
                    for side in ("before","after") for k in ("benefit","both_skills")})
    summary.update(profiles=len(data),cases=len(cases),indexed=len(skills),matching_counts=sum(d["equal"] for d in data),
                   changed_sets=sum(c["changed"]>0 for c in cases),min_candidates=min(d["matched"] for d in data))
    print(summary)
    OUT.write_text(json.dumps(dict(seed=4868,summary=summary,results=data),indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
