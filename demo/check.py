"""Run python -m demo.check against the locally running Tinix demo."""
import json
from urllib.request import urlopen

BASE = "http://127.0.0.1:8765"


def query(path, payload=None):
    from urllib.request import Request
    req = Request(BASE + path, data=json.dumps(payload).encode() if payload is not None else None,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def main():
    stats = query("/health")
    assert stats["total"] == 451940 and stats["searchable"] == 169574
    skills = query("/v1/skills:extract", {"text": "Canva and CapCut"})["skills"]
    profile = {"skill_ids": [s["skill_id"] for s in skills], "k": 50}
    plain = query("/v1/recommend", profile)
    ranked = query("/v1/recommend", {**profile, "preferred_benefits": ["thiet_bi"]})
    assert plain["matches"] == ranked["matches"] == 5389
    assert plain["jobs"][7]["id"] == ranked["jobs"][0]["id"] == "10433"
    assert ranked["items"][0]["original_rank"] == 8
    assert ranked["items"][0]["score"] == 1.3
    assert "Laptop" in ranked["items"][0]["matched_benefits"][0]["evidence"]
    print("Tinix archive and slide 4 walkthrough verified.")


if __name__ == "__main__":
    main()
