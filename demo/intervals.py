"""Reproduce pilot estimates and paired intervals from committed aggregate results."""
from pathlib import Path
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "deliverables/defense"


def intervals(p, data):
    rng = np.random.default_rng(4868)
    n, a, b = p["n"], p["added"], p["lost"]
    pairs = rng.multinomial(n, [a/n,b/n,(n-a-b)/n], 10000)
    x = np.array([[j["scan_ms"],j["index_ms"],
                   np.mean([c["after"]["benefit"]-c["before"]["benefit"] for c in j["cases"].values()])]
                  for j in data])
    z = x[rng.integers(0,len(x),(10000,len(x)))]
    def ci(v):
        return np.quantile(v,[0.025,0.975]).tolist()
    return {"job_coverage_gap":ci((pairs[:,0]-pairs[:,1])/n),
            "ratio_of_medians":ci(np.median(z[:,:,0],1)/np.median(z[:,:,1],1)),
            "benefit_gap":ci(z[:,:,2].mean(1))}


if __name__ == "__main__":
    p = json.loads((ROOT/"wm2-pilot.json").read_text(encoding="utf-8-sig"))["pilot"]
    d = json.loads((ROOT/"architecture-ablation.json").read_text(encoding="utf-8-sig"))
    print(json.dumps(intervals(p,d["results"]),indent=2))
