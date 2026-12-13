"""Publish the completed census as a separate deck, without replacing the pilot."""
import argparse
from pathlib import Path
import hashlib
import json
import sqlite3
import time
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from demo.census import INDEX, counts, PILOT
from demo.engine import CHECKPOINT
from demo.jobs import DB

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables/slides"


def publish(result, target):
    r = result["progress"]
    n = r["n"]
    assert n == result["total"] == 451940 and r["dictionary"] == 169574
    assert r["union"] == r["dictionary"]+r["added"] == r["phobert"]+r["lost"]
    with ZipFile(OUT/"JobLens-HUST.pptx") as src, ZipFile(target,"w") as dest:
        if result["sha256"].encode() not in src.read("ppt/notesSlides/notesSlide5.xml"):
            raise ValueError("The deck and the index have different model fingerprints")
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "ppt/slides/slide6.xml":
                fields = ET.fromstring(data).findall(".//{*}t")
                title = f"PhoBERT covers {100*r['phobert']/n:.1f}% of Tinix job postings"
                values = [title,"6", "All 451,940 cleaned postings   /   Coverage requires at least one detected skill"]
                for label,key in [("Dictionary","dictionary"),("PhoBERT","phobert"),("Either method","union")]:
                    values += [label,f"{100*r[key]/n:.1f}%",f"{r[key]:,} of {n:,}"]
                values += [f"PhoBERT alone covered {r['added']:,} jobs. The dictionary alone covered {r['lost']:,}.",
                           f"Full Tinix archive   /   Coverage gap: {100*(r['phobert']-r['dictionary'])/n:+.2f} percentage points. This does not measure recall."]
                import re
                it = iter(values)
                if len(fields)!=len(values):
                    raise ValueError("Slide 6 layout changed")
                data = re.sub(rb"<a:t>[^<]*</a:t>",lambda m:b"<a:t>"+next(it).encode()+b"</a:t>", data)
                assert [x.text for x in ET.fromstring(data).findall(".//{*}t")] == values
            if info.filename == "ppt/notesSlides/notesSlide6.xml":
                import re
                data = re.sub(rb"<a:t>The 37.52%[^<]*</a:t>",
                    f"<a:t>All {n:,} postings were processed. Both methods found skills in {r['both']:,} jobs and neither did in {n-r['union']:,}. A detected span can still be wrong. Show the precision audit on slide 7.</a:t>".encode(),data)
                assert b"Both methods" in data
            dest.writestr(info,data)


def run(wait):
    with (CHECKPOINT/"model.safetensors").open("rb") as f:
        sha = hashlib.file_digest(f,"sha256").hexdigest()
    with sqlite3.connect(DB) as db:
        total = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
    while True:
        with sqlite3.connect(INDEX.as_uri()+"?mode=ro",uri=True) as db:
            meta = db.execute("SELECT sha,total,seed FROM meta").fetchone()
            if meta[:2] != (sha,total):
                raise ValueError("Wrong model or archive")
            n = db.execute("SELECT count(*) FROM processed").fetchone()[0]
            if n == total:
                result = dict(sha256=sha,total=total,seed=meta[2],progress=counts(db),pilot=counts(db,PILOT))
                if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise RuntimeError("Index integrity check failed")
                break
        if not wait:
            print(n,"of",total,"processed")
            return
        time.sleep(180)
    path = OUT/"JobLens-HUST-full.pptx"
    tmp = path.with_suffix(".temp")
    publish(result,tmp)
    tmp.replace(path)
    (ROOT/"deliverables/defense/wm2-full.json").write_text(json.dumps(result,indent=2), encoding="utf-8")
    print(result,flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait",action="store_true")
    run(ap.parse_args().wait)
