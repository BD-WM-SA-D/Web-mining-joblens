"""Validate the archived WM2 inputs before running the original seed-1 recipe."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from experiments.runlog import ids_sha256

ROOT = Path(__file__).resolve().parents[1]
WEAK = ROOT / "data/weak/wm2_weak_llm.bio.jsonl"
DEV = ROOT / "data/annotation/skill_batch1.bio.jsonl"
TEST = ROOT / "data/annotation/skill_test1.bio.jsonl"
MODEL = ROOT / "data/models/wm2-phobert-llm-s1"
DEV_IDS = "dfb894cac053600b1767bb478a3c13e14ba73fcbf7639ec3d5fd6f825666a2f1"
TEST_IDS = "f9e7f2f91366dec1e518a1565954a3cb966afcbaa8e5125df2897da51340812f"


def check(path, size, checksum=None):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    ids = [r["id"] for r in rows]
    if len(set(ids)) != size or len(rows) != size:
        raise ValueError(f"Unexpected row count or duplicate IDs in {path}")
    if checksum and ids_sha256(ids) != checksum:
        raise ValueError(f"ID fingerprint mismatch: {path}")
    if any(len(r["tags"]) != len(r["tokens"]) for r in rows):
        raise ValueError(f"Misaligned annotations in {path}")
    if path == WEAK:
        pos = sum("B-SKILL" in r["tags"] for r in rows)
        spans = sum(r["tags"].count("B-SKILL") for r in rows)
        if (pos, spans) != (8859, 21891):
            raise ValueError("Weak labels differ from WM2 counts")
    return set(ids)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--base", default="vinai/phobert-base-v2")
    args = parser.parse_args()
    for path in (WEAK, DEV, TEST):
        print("Found" if path.is_file() else "Missing", path.relative_to(ROOT))
    if not WEAK.is_file() or not DEV.is_file():
        raise SystemExit("Original training and development labels required. No replacement data used.")
    train_ids = check(WEAK, 24144)
    dev_ids = check(DEV, 300, DEV_IDS)
    test_ids = check(TEST, 1000, TEST_IDS) if TEST.is_file() else set()
    if train_ids & dev_ids or train_ids & test_ids or dev_ids & test_ids:
        raise ValueError("Overlapping sentence IDs")
    if args.train:
        if MODEL.exists():
            raise SystemExit(f"Refusing to overwrite {MODEL}")
        subprocess.run([sys.executable, "-m", "ie.phobert", "train", "--weak", "llm",
                        "--seed", "1", "--base", args.base, "--epochs", "3", "--bs", "16",
                        "--lr", "3e-5", "--neg-ratio", "0.3", "--max-len", "256",
                        "--o-weight", "1.0"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
