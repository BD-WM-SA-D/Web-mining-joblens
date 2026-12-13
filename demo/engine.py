"""Shared extraction for CV queries and on-demand inspection of job text."""
import os
import re
from pathlib import Path
from threading import Lock

from demo.jobs import DB

CHECKPOINT = DB.parents[2] / "demo-models" / "skill-extractor"
INFERENCE = Lock()


def configure():
    explicit = os.getenv("JOBLENS_MINING_SKILL_MODEL")
    chosen = Path(explicit) if explicit else CHECKPOINT
    if not explicit:
        weights = chosen / "model.safetensors"
        if not weights.is_file() or weights.stat().st_size < 1024:
            raise FileNotFoundError("Missing WM2 weights. Run git lfs pull from the repository root.")
    if not (chosen / "config.json").exists():
        raise FileNotFoundError(f"Missing PhoBERT checkpoint: {chosen}")
    os.environ["JOBLENS_MINING_SKILL_MODEL"] = str(chosen.resolve())
    os.environ.setdefault("JOBLENS_TORCH_THREADS", "3")
    os.environ["JOBLENS_IMAGE_VERSION"] = chosen.name
    return chosen


def phrase_key(text):
    return "text:" + text.strip().casefold().encode().hex()


def phrase(key):
    if not key.startswith("text:") or len(key) > 405:
        return ""
    try:
        value = bytes.fromhex(key[5:]).decode()
    except ValueError:
        return ""
    if not re.search(r"\w", value) or len(value.strip()) < 2:
        return ""
    return value if phrase_key(value) == key else ""


def extract(text, mining):
    from ie.skill_model import TOKEN_RE
    from demo.search import lookup
    from tinix.skills import norm_span

    # Bound each sequence before inference so long, single-line profiles survive truncation.
    chunks = []
    for line in text.splitlines():
        tokens = list(TOKEN_RE.finditer(line))
        for i in range(0, len(tokens), 64):
            chunks.append(line[tokens[i].start():tokens[min(i+63, len(tokens)-1)].end()])
    with INFERENCE:
        predictions = mining.skill_model.spans(chunks)
    found = {}
    for chunk, spans in zip(chunks, predictions):
        for start, end in spans:
            raw = re.sub(r"(?i)^(?:and|và|hoặc|or)\s+|\s+(?:and|và|hoặc|or)$", "", chunk[start:end]).strip(" ,.;:!?")
            if raw.casefold() in {"social", "content", "apps", "và", "and", "using", "with", "có", "tôi", "kinh nghiệm"}:
                continue
            name = norm_span(raw, mining.catalog)
            if not name:
                continue
            item = mining.catalog.lookup(name)
            if item:
                key, label = item.skill_id, item.label
            elif len(name) <= 60 and len(name.split()) <= 6 and re.search(r"\w", name) and lookup(name):
                key, label = phrase_key(name), raw
            else:
                continue
            found[key] = dict(skill_id=key, label=label, surface_form=raw, source="PhoBERT")
    for _, _, raw, item in mining.catalog.extract(text):
        if item.skill_id in found:
            found[item.skill_id]["source"] = "PhoBERT + dictionary"
        else:
            found[item.skill_id] = dict(skill_id=item.skill_id, label=item.label,
                                        surface_form=raw, source="Dictionary")
    return list(found.values())
