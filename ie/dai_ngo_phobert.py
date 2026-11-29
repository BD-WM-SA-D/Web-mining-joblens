"""PhoBERT-base-v2 phân loại đa nhãn nhóm đãi ngộ ở cấp câu, so với baseline từ khóa.

    uv run --group ml python -m ie.dai_ngo_phobert --cv 5 --weak --pos-weight --lr 5e-5 --epochs 20  # chọn cấu hình trên dev
    uv run --group ml python -m ie.dai_ngo_phobert --weak --pos-weight --lr 5e-5 --epochs 20 --seeds 1 2 3  # chấm test

- Cấu hình chọn bằng kiểm định chéo 5 phần trên dev (chia theo tin), không dò trên test.
- --weak: học trước trên nhãn yếu (luật từ khóa) của các tin chưa gán, bỏ tin thuộc dev/test và câu trùng nguyên văn
  với câu đã gán; sau đó học trên câu người gán. Nhãn yếu chỉ dùng để train.
- --pos-weight: tăng trọng số câu dương theo tần suất nhóm. Thiếu nó, mô hình đoán rỗng cho mọi câu.
- Không có --cv: train trên toàn bộ dev, chấm test đã đóng băng một lần cho mỗi seed. Ngưỡng 0,5.
- Đầu vào: một từ chỉ mục của tin ("quyền_lợi" hoặc "mô_tả") rồi đến câu đã tách từ bằng underthesea.
- Câu không có nhóm nào vượt ngưỡng được xem là không có đãi ngộ.
- So với baseline bằng bootstrap ghép cặp trên câu test (2000 lần): khoảng tin cậy 95% của chênh lệch macro-F1.
- Chạy trên máy, không gửi câu ra ngoài. Mô hình nhãn yếu lưu ở data/models/ (đã gitignore).
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from annotation.split_dai_ngo import fingerprint
from ie.dai_ngo_rules import GROUPS, predict
from ie.eval_dai_ngo import macro, score

ROOT = Path(__file__).resolve().parents[1]
BASE = "vinai/phobert-base-v2"
SECTION_WORD = {"ben": "quyền_lợi", "desc": "mô_tả"}


def load(merged: Path, split: Path) -> tuple[list[dict], list[dict]]:
    rows = json.loads(merged.read_text("utf-8"))
    sp = json.loads(split.read_text("utf-8"))
    test = [r for r in rows if sp["side"][r["id"]] == "test"]
    if fingerprint(test) != sp["test_fingerprint"]:
        raise SystemExit("Nhãn tập test đã đổi so với lúc chia. Dừng.")
    return [r for r in rows if sp["side"][r["id"]] == "dev"], test


def to_input(rows: list[dict]) -> list[str]:
    from underthesea import word_tokenize

    return [f"{SECTION_WORD[r['section']]} {word_tokenize(r['text'], format='text')}" for r in rows]


def run_seed(
    seed: int,
    dev: list[dict],
    test: list[dict],
    args,
    base: str = BASE,
    epochs: int | None = None,
    save_to: Path | None = None,
) -> list[set[str]]:
    """Train trên `dev`, trả nhóm dự đoán cho `test` (khi kiểm định chéo: hai phần của dev)."""
    import numpy as np
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    epochs = epochs or args.epochs
    tok = AutoTokenizer.from_pretrained(base)
    model = AutoModelForSequenceClassification.from_pretrained(
        base, num_labels=len(GROUPS), problem_type="multi_label_classification"
    ).to(device)

    def enc(texts):
        return tok(texts, truncation=True, max_length=args.max_len, padding=True, return_tensors="pt")

    x_dev = to_input(dev)
    y_dev = torch.tensor([[float(g in r["labels"]) for g in GROUPS] for r in dev])
    steps = epochs * ((len(dev) + args.bs - 1) // args.bs)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
    pos = y_dev.mean(0).clamp(min=0.02)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=((1 - pos) / pos).to(device) if args.pos_weight else None)
    model.train()
    for ep in range(epochs):
        total = 0.0
        order = list(range(len(dev)))
        random.shuffle(order)
        for i in range(0, len(order), args.bs):
            idx = order[i : i + args.bs]
            batch = enc([x_dev[j] for j in idx]).to(device)
            loss = loss_fn(model(**batch).logits, y_dev[idx].to(device))
            loss.backward()
            total += loss.item() * len(idx)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
        if args.verbose:
            print(f"  epoch {ep + 1}: loss {total / len(dev):.4f}")

    if save_to:
        model.save_pretrained(save_to)
        tok.save_pretrained(save_to)
    model.eval()
    x_test, preds = to_input(test), []
    with torch.no_grad():
        for i in range(0, len(x_test), 32):
            probs = torch.sigmoid(model(**enc(x_test[i : i + 32]).to(device)).logits).cpu()
            preds += [{g for g, p in zip(GROUPS, row) if p >= args.threshold} for row in probs.tolist()]
    if args.save:
        out_dir = ROOT / "data" / "models" / f"dai-ngo-phobert-s{seed}"
        model.save_pretrained(out_dir)
        tok.save_pretrained(out_dir)
    return preds


def weak_pool(labeled: list[dict], desc_share: float, seed: int) -> list[dict]:
    """Câu từ các tin KHÔNG nằm trong tập đã gán, gán nhãn yếu bằng luật từ khóa. Chỉ dùng để train.

    Bỏ mọi tin có câu trong dev hoặc test, và mọi câu trùng nguyên văn với câu đã gán (tin khác của cùng công ty
    hay lặp lại câu quyền lợi). Câu mục mô tả lấy một phần làm ví dụ không có đãi ngộ.
    """
    from annotation.sample_dai_ngo_batch import load_postings, mask_pii, sentences_of

    used = {r["id"].rsplit("-", 1)[0] for r in labeled}
    seen = {r["text"].strip().lower() for r in labeled}
    ben, desc = [], []
    for p in load_postings():
        if f"{p['source']}-{p['source_job_id']}" in used:
            continue
        for tag, _, sent in sentences_of(p):
            text = mask_pii(sent)
            if text.strip().lower() in seen:
                continue
            seen.add(text.strip().lower())
            row = {"section": tag, "text": text, "labels": sorted(predict(text)) or ["khong_co"]}
            (ben if tag == "ben" else desc).append(row)
    rng = random.Random(seed)
    rng.shuffle(desc)
    return ben + desc[: int(len(ben) * desc_share)]


def weak_model(dev: list[dict], test: list[dict], seed: int, args) -> str:
    """Train PhoBERT trên nhãn yếu (một lần cho mỗi seed), lưu vào data/models/, trả đường dẫn."""
    out = ROOT / "data" / "models" / f"dai-ngo-weak-s{seed}"
    if (out / "config.json").exists():
        return str(out)
    pool = weak_pool(dev + test, args.desc_share, seed)
    print(f"nhãn yếu: {len(pool)} câu, train {args.weak_epochs} epoch", flush=True)
    run_seed(seed, pool, pool[:1], args, epochs=args.weak_epochs, save_to=out)
    return str(out)


def cross_validate(dev: list[dict], args, test: list[dict] | None = None) -> None:
    """Chia dev thành k phần theo tin; mỗi phần lần lượt làm phần chấm. In macro-F1 gộp của mô hình và baseline."""
    import hashlib

    fold = {r["id"]: int(hashlib.sha1(r["id"].rsplit("-", 1)[0].encode()).hexdigest(), 16) % args.cv for r in dev}
    for seed in args.seeds:
        preds: dict[str, set[str]] = {}
        t0 = time.time()
        base = weak_model(dev, test or [], seed, args) if args.weak else BASE
        for k in range(args.cv):
            tr = [r for r in dev if fold[r["id"]] != k]
            ev = [r for r in dev if fold[r["id"]] == k]
            preds.update(zip([r["id"] for r in ev], run_seed(seed, tr, ev, args, base=base)))
        p = [preds[r["id"]] for r in dev]
        s, b = score(dev, p), score(dev)
        print(
            f"CV{args.cv} seed {seed}: macro-F1 mô hình {macro(s):.3f} | baseline {macro(b):.3f} | {time.time() - t0:.0f}s"
        )
        print("  " + ", ".join(f"{g} {s[g][2]:.2f}" for g in GROUPS))


def bootstrap_delta(test: list[dict], a: list[set[str]], b: list[set[str]], reps: int = 2000) -> tuple[float, float]:
    """Khoảng tin cậy 95% của macro-F1(a) - macro-F1(b), lấy mẫu lại câu test có hoàn lại."""
    rng = random.Random(0)
    n, deltas = len(test), []
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        rows = [test[i] for i in idx]
        deltas.append(macro(score(rows, [a[i] for i in idx])) - macro(score(rows, [b[i] for i in idx])))
    deltas.sort()
    return deltas[int(0.025 * reps)], deltas[int(0.975 * reps)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--merged", type=Path, default=ROOT / "data/annotation/dai_ngo_main.merged.json")
    ap.add_argument("--split", type=Path, default=ROOT / "data/annotation/dai_ngo_main.split.json")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--bs", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=128)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--pos-weight", action="store_true", help="tăng trọng số câu dương theo tần suất nhóm")
    ap.add_argument("--cv", type=int, default=0, help="k>0: kiểm định chéo k phần trên dev (theo tin), không đụng test")
    ap.add_argument(
        "--weak", action="store_true", help="học trước trên nhãn yếu của tin chưa gán, rồi mới học nhãn người"
    )
    ap.add_argument("--weak-epochs", type=int, default=2)
    ap.add_argument("--desc-share", type=float, default=0.25, help="số câu mô tả (không đãi ngộ) so với câu quyền lợi")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--preds-out", type=Path, help="ghi dự đoán trên test (baseline và từng seed) ra file JSON")
    args = ap.parse_args()

    dev, test = load(args.merged, args.split)
    if args.cv:
        cross_validate(dev, args, test)
        return
    base_preds = [predict(r["text"]) for r in test]
    base = score(test, base_preds)
    print(f"dev {len(dev)} câu, test {len(test)} câu. Baseline từ khóa test macro-F1 = {macro(base):.3f}")
    per_seed = {}
    saved = {"baseline": {r["id"]: sorted(p) for r, p in zip(test, base_preds)}}
    for seed in args.seeds:
        t0 = time.time()
        start = weak_model(dev, test, seed, args) if args.weak else BASE
        preds = run_seed(seed, dev, test, args, base=start)
        s = score(test, preds)
        lo, hi = bootstrap_delta(test, preds, base_preds)
        per_seed[seed] = s
        saved[f"s{seed}"] = {r["id"]: sorted(p) for r, p in zip(test, preds)}
        if args.preds_out:  # ghi sau mỗi seed để lỗi ở bước sau không làm mất dự đoán
            args.preds_out.write_text(json.dumps(saved, ensure_ascii=False, indent=1), "utf-8")
        print(
            f"seed {seed}: macro-F1 = {macro(s):.3f}, ΔF1 so baseline CI95 [{lo:+.3f}, {hi:+.3f}], {time.time() - t0:.0f}s"
        )
    print(f"\n{'nhóm':22} {'baseline':>8} " + " ".join(f"{'s' + str(k):>6}" for k in per_seed) + f" {'n':>4}")
    for g in GROUPS:
        print(
            f"{g:22} {base[g][2]:8.2f} " + " ".join(f"{per_seed[k][g][2]:6.2f}" for k in per_seed) + f" {base[g][3]:4d}"
        )


if __name__ == "__main__":
    main()
