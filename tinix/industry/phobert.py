"""PhoBERT-base-v2 phân loại ngành (15 nhóm) trên Tinix, nhãn yếu. Theo đăng ký trước trong experiments/results.md
("PhoBERT phân loại ngành – đăng ký trước", 2026-12-02). Chấm test lần hai.

    uv run --group ml python -u -m tinix.industry.phobert --seed 1
    uv run --group ml python -u -m tinix.industry.phobert --smoke      # thử nhanh, không chấm test

- Train: 2022–2024, mức "rõ", tối đa --cap tin mỗi lớp. Đầu vào là cặp (tên công việc, mô tả + yêu cầu) đã tách từ.
- Dev 6.000 tin (2025–2026, không trùng test) chỉ để theo dõi. Dùng model sau epoch cuối.
- Test: 296 tin người gán. Hai hệ `phobert` và `hybrid-phobert` (luật tên mức "rõ", còn lại PhoBERT); so với
  `tfidf-svm` và `hybrid` (train lại đúng cấu hình cũ) bằng bootstrap ghép cặp.
- Chạy trên máy. Model lưu ở data/models/ (gitignore). Không gửi dữ liệu ra ngoài.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from tinix.industry.title_rules import G, by_title_conf
from experiments.runlog import save_run
from tinix.industry.clf import SEED as SVM_SEED
from tinix.industry.clf import SNAPSHOT, SVM_C, TFIDF, load, sha
from tinix.industry.score_test import CHECK, GOLD, MANIFEST, macro_f1

ROOT = Path(__file__).resolve().parents[2]
BASE = "vinai/phobert-base-v2"
CODES = list(G)
CACHE = ROOT / "data/tinix/seg_cache"
MAX_WORDS = 300  # cắt thô trước khi tách từ cho nhanh; 256 subword ≈ 200 từ


def _seg(text: str) -> str:
    from underthesea import word_tokenize

    return word_tokenize(" ".join(text.split()[:MAX_WORDS]), format="text")


def segment(texts: list[str], tag: str) -> list[str]:
    key = hashlib.sha256("\x00".join(texts).encode()).hexdigest()[:16]
    p = CACHE / f"{tag}-{key}.parquet"
    if p.exists():
        return pd.read_parquet(p).seg.tolist()
    t0 = time.time()
    with Pool(12) as pool:
        out = pool.map(_seg, texts, chunksize=64)
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"seg": out}).to_parquet(p, index=False)
    print(f"  tách từ {tag}: {len(texts):,} văn bản, {time.time() - t0:.0f}s", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cap", type=int, default=4000)
    ap.add_argument("--n-dev", type=int, default=6000)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    import torch
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.svm import LinearSVC
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    t_all = time.time()
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    d = load()
    d["id"] = d.id.astype(str)
    checked = set(pd.read_csv(CHECK, encoding="utf-8-sig", dtype=str).id)
    gold = pd.read_csv(GOLD, encoding="utf-8-sig", dtype=str).fillna("")
    gold["g"] = gold.nganh.str.strip().str.upper()
    gold = gold[gold.g.isin(CODES)].reset_index(drop=True)
    test_ids = set(pd.read_csv(GOLD, encoding="utf-8-sig", dtype=str).id)

    pool_tr = d[~d.id.isin(checked) & (d.industry_conf == "rõ") & (d.year <= 2024)]
    tr = pd.concat(
        [g.sample(min(args.cap, len(g)), random_state=args.seed) for _, g in pool_tr.groupby("industry_code")]
    )
    dv = d[~d.id.isin(checked | test_ids) & (d.industry_conf == "rõ") & (d.year >= 2025)].sample(
        args.n_dev, random_state=args.seed
    )
    te = gold[["id", "g"]].merge(d, on="id", how="left")
    if args.smoke:
        tr, dv, args.epochs = tr.sample(400, random_state=0), dv.head(200), 1
    print(
        f"train {len(tr):,} · dev {len(dv):,} · test {len(te)} · lớp/train {tr.industry_code.value_counts().to_dict()}",
        flush=True,
    )

    lab = {c: i for i, c in enumerate(CODES)}
    xs = {
        k: (segment(df.job_title.tolist(), f"{k}-title"), segment(df.text.tolist(), f"{k}-text"))
        for k, df in (("train", tr), ("dev", dv), ("test", te))
    }
    y_tr = torch.tensor([lab[c] for c in tr.industry_code])

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tok = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=len(CODES)).to(device)

    def enc(titles, bodies):
        return tok(
            titles, bodies, truncation="only_second", max_length=args.max_len, padding=True, return_tensors="pt"
        ).to(device)

    def predict(split: str) -> np.ndarray:
        model.eval()
        ti, bo = xs[split]
        out = []
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
            for i in range(0, len(ti), 32):
                out += model(**enc(ti[i : i + 32], bo[i : i + 32])).logits.argmax(-1).tolist()
        model.train()
        return np.array([CODES[i] for i in out])

    n = len(tr)
    steps = args.epochs * ((n + args.bs * args.accum - 1) // (args.bs * args.accum))
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, int(0.06 * steps), steps)
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")
    loss_fn = torch.nn.CrossEntropyLoss()
    model.train()
    t_train = time.time()
    dev_log = []
    for ep in range(args.epochs):
        order = list(range(n))
        random.shuffle(order)
        total, t_ep = 0.0, time.time()
        for k, i in enumerate(range(0, n, args.bs)):
            idx = order[i : i + args.bs]
            with torch.autocast("cuda", dtype=torch.float16, enabled=device.type == "cuda"):
                logits = model(**enc([xs["train"][0][j] for j in idx], [xs["train"][1][j] for j in idx])).logits
                loss = loss_fn(logits.float(), y_tr[idx].to(device)) / args.accum
            scaler.scale(loss).backward()
            total += loss.item() * args.accum * len(idx)
            if (k + 1) % args.accum == 0 or i + args.bs >= n:
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt)
                scaler.update()
                sched.step()
                opt.zero_grad()
            if k and k % 500 == 0:
                el = time.time() - t_ep
                print(
                    f"  epoch {ep + 1}: {i + len(idx):,}/{n:,} tin, loss {total / (i + len(idx)):.4f}, "
                    f"{el / 60:.1f} phút, còn ~{el / (i + len(idx)) * (n - i - len(idx)) / 60:.0f} phút/epoch",
                    flush=True,
                )
        pdv = predict("dev")
        f, a = macro_f1(dv.industry_code.values, pdv), float((pdv == dv.industry_code.values).mean())
        dev_log.append(
            {"epoch": ep + 1, "loss": round(total / n, 4), "dev_f1_macro": round(f, 4), "dev_acc": round(a, 4)}
        )
        print(
            f"epoch {ep + 1} xong ({(time.time() - t_ep) / 60:.1f} phút): loss {total / n:.4f} · dev (nhãn yếu) "
            f"macro-F1 {f:.3f} acc {a:.3f}",
            flush=True,
        )
    t_train = time.time() - t_train
    if args.smoke:
        print(f"SMOKE xong, {time.time() - t_all:.0f}s")
        return

    out_dir = ROOT / "data/models" / f"industry-phobert-s{args.seed}"
    model.save_pretrained(out_dir)
    tok.save_pretrained(out_dir)

    # --- test
    y = te.g.values
    p_bert = predict("test")
    rules = [by_title_conf(t) for t in te.job_title]
    # SVM đúng cấu hình cũ để so ghép cặp
    svm_tr = d[~d.id.isin(checked) & (d.industry_conf == "rõ") & (d.year <= 2024)]
    vec = TfidfVectorizer(**TFIDF)
    p_svm = (
        LinearSVC(C=SVM_C, random_state=SVM_SEED)
        .fit(vec.fit_transform(svm_tr.text), svm_tr.industry_code)
        .predict(vec.transform(te.text))
    )
    hyb = lambda base: np.array([g if c == "rõ" else s for (g, c), s in zip(rules, base)])  # noqa: E731
    preds = {"phobert": p_bert, "hybrid-phobert": hyb(p_bert), "tfidf-svm": p_svm, "hybrid": hyb(p_svm)}

    import json

    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    stratum = {it["id"]: (it["weak"] if isinstance(it["weak"], str) else "(không)") for it in man["items"]}
    w = np.array([man["weights"][stratum[i]] for i in te.id])
    B, m = 2000, len(y)
    boot = np.random.default_rng(0).integers(0, m, size=(B, m))

    def ci(f):
        v = np.sort([f(ix) for ix in boot])
        return [round(float(v[int(0.025 * B)]), 4), round(float(v[int(0.975 * B) - 1]), 4)]

    from sklearn.metrics import f1_score

    print(f"\n# Test người gán (n={m}) – chấm lần hai")
    for name in ("phobert", "hybrid-phobert", "tfidf-svm", "hybrid"):
        p = preds[name]
        ok = p == y
        met = {
            "f1_macro": macro_f1(y, p),
            "accuracy": float(ok.mean()),
            "accuracy_weighted": float((w * ok).sum() / w.sum()),
            "coverage": 1.0,
        }
        met |= {
            f"f1_{c.lower()}": float(v)
            for c, v in zip(CODES, f1_score(y, p, labels=CODES, average=None, zero_division=0))
        }
        c95 = {"f1_macro": ci(lambda ix, p=p: macro_f1(y[ix], p[ix])), "accuracy": ci(lambda ix, ok=ok: ok[ix].mean())}
        print(
            f"  {name:15} macro-F1 {met['f1_macro']:.3f} {c95['f1_macro']}  acc {met['accuracy']:.3f}  "
            f"acc_w {met['accuracy_weighted']:.3f}",
            flush=True,
        )
        if name.endswith("phobert"):
            save_run(
                task="IND",
                method=name,
                eval_set="nganh_test",
                split="test",
                metrics=met,
                ids=te.id.tolist(),
                command=f"uv run --group ml python -u -m tinix.industry.phobert --seed {args.seed}",
                seed=args.seed,
                snapshot=SNAPSHOT,
                n_gold=m,
                ci95=c95,
                baseline_of="hybrid" if "hybrid" in name else "tfidf-svm",
                train={
                    "snapshot": SNAPSHOT,
                    "clean_sha256_16": sha(ROOT / "data/tinix/clean.parquet"),
                    "industry_sha256_16": sha(ROOT / "data/tinix/industry.parquet"),
                    "gold_sha256_16": sha(GOLD),
                    "n_items": len(tr),
                    "cap_per_class": args.cap,
                    "params": {
                        "base": BASE,
                        "lr": args.lr,
                        "epochs": args.epochs,
                        "bs": args.bs * args.accum,
                        "max_len": args.max_len,
                        "warmup": 0.06,
                        "fp16": True,
                        "input": "(tên công việc, mô tả + yêu cầu) tách từ underthesea",
                    },
                    "dev_log": dev_log,
                    "note": "chấm test lần hai, cấu hình đăng ký trước",
                },
                runtime={
                    "seconds": round(t_train),
                    "hardware": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
                },
            )
    print("\n# So sánh ghép cặp")
    for a, b in (("phobert", "tfidf-svm"), ("hybrid-phobert", "hybrid"), ("phobert", "hybrid")):
        pa, pb = preds[a], preds[b]
        print(
            f"  {a} − {b}: ΔF1 {macro_f1(y, pa) - macro_f1(y, pb):+.3f} "
            f"{ci(lambda ix: macro_f1(y[ix], pa[ix]) - macro_f1(y[ix], pb[ix]))} · Δacc "
            f"{float((pa == y).mean() - (pb == y).mean()):+.3f} "
            f"{ci(lambda ix: (pa[ix] == y[ix]).mean() - (pb[ix] == y[ix]).mean())}",
            flush=True,
        )
    print("\n# F1 từng lớp (test)")
    for c in CODES:
        print(
            f"  {c:5} n={int((y == c).sum()):3}  "
            + "  ".join(
                f"{k} {f1_score(y, v, labels=[c], average='macro', zero_division=0):.2f}" for k, v in preds.items()
            )
        )
    print(f"\nTổng thời gian {(time.time() - t_all) / 60:.0f} phút · model → {out_dir}")


if __name__ == "__main__":
    main()
