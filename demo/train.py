"""Train a separate demo BIO head on frozen PhoBERT features. No test annotations."""
import hashlib
import json
import random
import urllib.request
from pathlib import Path

import torch
from transformers import PhobertTokenizer, RobertaForTokenClassification
from annotation.preannotate_dict import load_aliases
from ie.baseline_dict import build_index, tag
from ie.weak_rules import EXTRA_FORMS
from ie.skill_model import TOKEN_RE
from ie.phobert import LABELS, encode, segment, to_units
from demo.jobs import DB
from demo.__main__ import read_jobs

MODELS = DB.parent.parent / "models"
BASE = MODELS / "base"
OUT = MODELS / "demo-phobert"
SOURCE = "VoVanPhuc/sup-SimCSE-VietNamese-phobert-base"
REV = "608779b86741a8acd8c8d38132974ff04086b138"
SHA = "2559811f500b42fa23b8fe313d94a9503299aff1f0e0f58fdd4824571cb4423c"


def download():
    BASE.mkdir(parents=True, exist_ok=True)
    for name in ["config.json", "vocab.txt", "bpe.codes", "tokenizer_config.json",
                 "special_tokens_map.json", "added_tokens.json", "model.safetensors"]:
        dest = BASE / name
        if not dest.exists():
            tmp = dest.with_suffix(".part")
            urllib.request.urlretrieve(f"https://huggingface.co/{SOURCE}/resolve/{REV}/{name}", tmp)
            tmp.replace(dest)
    with (BASE / "model.safetensors").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("Check the PhoBERT encoder download")


def examples(tok):
    import sqlite3

    rng = random.Random(7)
    forms = sorted(set(load_aliases() + list(EXTRA_FORMS)))
    index = build_index(forms)
    with sqlite3.connect(DB) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM candidates WHERE year<=2024 ORDER BY id")]
    texts = []
    for j in read_jobs(rng.sample(ids, 960)):
        words = TOKEN_RE.findall(j["requirements"] + " " + j["duties"])
        matches = [i for i, t in enumerate(tag(words, *index)) if t == "B-SKILL"]
        start = max(0, rng.choice(matches) - rng.randint(3, 14)) if matches else 0
        texts.append(words[start:start + 24])
    rng.shuffle(forms)
    for i, form in enumerate(forms):
        template = rng.choice(["Tôi sử dụng {} và {}.", "Thành thạo {}, {}.",
                               "I work with {} and {}.", "Kinh nghiệm về {} hoặc {}.",
                               "Yêu cầu biết {} và {}.", "Có kiến thức {} và {}."])
        texts.append(TOKEN_RE.findall(template.format(form, forms[i-1])))
    for words in texts:
        units = segment(words)
        labels = to_units(tag(words, *index), units)
        yield encode(tok, units, labels, 96)


def train(*, packaged=False, dest=OUT):
    torch.manual_seed(7)
    torch.set_num_threads(3)
    download()
    tok = PhobertTokenizer.from_pretrained(BASE)
    model = RobertaForTokenClassification.from_pretrained(
        BASE, num_labels=3, id2label=dict(enumerate(LABELS)),
        label2id={s: i for i, s in enumerate(LABELS)})
    model.roberta.requires_grad_(False).eval()
    if packaged:
        from safetensors.torch import load_file
        model.classifier.load_state_dict(load_file(Path(__file__).with_name("skill-head.safetensors")))
        export(model, tok, 1475, dest)
        return
    rows = sorted(examples(tok), key=lambda r: len(r[0]))
    print("Training examples:", len(rows), flush=True)
    xs, ys = [], []
    with torch.no_grad():
        for start in range(0, len(rows), 24):
            batch = rows[start:start+24]
            width = max(len(r[0]) for r in batch)
            ids = torch.full((len(batch), width), tok.pad_token_id)
            gold = torch.full_like(ids, -100)
            for i, (x, y, _) in enumerate(batch):
                ids[i, :len(x)] = torch.tensor(x)
                gold[i, :len(y)] = torch.tensor(y)
            hidden = model.roberta(ids, attention_mask=ids.ne(tok.pad_token_id)).last_hidden_state
            xs.append(hidden[gold != -100])
            ys.append(gold[gold != -100])
            if start % 240 == 0:
                print("Encoded", start, flush=True)
    x, y = torch.cat(xs), torch.cat(ys)
    head = model.classifier
    optim = torch.optim.AdamW(head.parameters(), lr=0.003)
    for _ in range(24):
        for ix in torch.randperm(len(y)).split(512):
            optim.zero_grad()
            logits = head(torch.nn.functional.dropout(x[ix], 0.15))
            loss = torch.nn.functional.cross_entropy(logits, y[ix], weight=torch.tensor([1., 2., 3.]))
            loss.backward()
            optim.step()
    export(model, tok, len(rows), dest)


def export(model, tok, count, dest):
    model.save_pretrained(dest)
    tok.save_pretrained(dest)
    (dest / "demo.json").write_text(json.dumps(dict(source=SOURCE, revision=REV, rows=count,
                                                     seed=7, encoder="frozen", labels="weak BIO")))


if __name__ == "__main__":
    train()
