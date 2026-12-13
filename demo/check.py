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
    assert stats["full_text"] == 451940 and stats["model"]
    if stats["model"] == "demo-phobert":
        tags = query("/v1/skills:extract", {"text": "Tôi biết kiểm thử phần mềm và thiết kế hệ thống."})["skills"]
        assert any(t["source"] == "PhoBERT" for t in tags)
        ids = [t["skill_id"] for t in tags]
        hybrid = query("/v1/recommend", {"skill_ids": ids, "k": 1})
        assert hybrid["matches"] == 2749 and hybrid["outside_dictionary"] == 476
        assert query("/v1/recommend", {"skill_ids": ids, "mode": "dictionary", "k": 1})["matches"] == 526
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
