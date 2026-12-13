"""Chạy mô hình PhoBERT trích kỹ năng đã huấn luyện trên văn bản tự do: văn bản → các span ký tự.

Dùng cho mining-service khi đặt `JOBLENS_MINING_SKILL_MODEL`. Văn bản được tách dòng và tách token như lúc
huấn luyện (`ie.phobert`), dự đoán nhãn BIO rồi đổi ngược về vị trí ký tự trong văn bản gốc.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

TOKEN_RE = re.compile(r"\w+[+#]*|[^\w\s]")  # cùng cách tách token với annotation/export_bio.py
SENT_RE = re.compile(r"[^\n]+")  # mô hình train trên từng dòng của mô tả


def bio_spans(tokens: list[tuple[int, int]], tags: list[str]) -> list[tuple[int, int]]:
    """Tag BIO trên token → (start, end) ký tự."""
    spans, cur = [], None
    for (s, e), t in zip(tokens, tags, strict=True):
        if t == "B-SKILL" or (t == "I-SKILL" and cur is None):
            if cur:
                spans.append(cur)
            cur = [s, e]
        elif t == "I-SKILL":
            cur[1] = e
        else:
            if cur:
                spans.append(cur)
            cur = None
    if cur:
        spans.append(cur)
    return [tuple(x) for x in spans]


class PhoBERT:
    def __init__(self, model_dir: Path, max_len: int = 256) -> None:
        import torch
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        from common.cpu import setup_torch_threads

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if self.device.type == "cpu":
            print(f"torch dùng {setup_torch_threads()} luồng CPU", flush=True)
        self.tok = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForTokenClassification.from_pretrained(model_dir).to(self.device)
        self.max_len = max_len

    def spans(self, texts: list[str]) -> list[list[tuple[int, int]]]:
        """Mỗi văn bản → các span kỹ năng (ký tự). Tách dòng, tách token như lúc train, rồi ghép lại."""
        from ie.phobert import predict, prepare

        units, where = [], []  # where: (văn bản thứ i, offset dòng, token offsets)
        for i, text in enumerate(texts):
            for m in SENT_RE.finditer(text or ""):
                toks = [(t.start(), t.end()) for t in TOKEN_RE.finditer(m.group())]
                if toks:
                    units.append({"id": f"{i}:{m.start()}", "tokens": [m.group()[s:e] for s, e in toks]})
                    where.append((i, m.start(), toks))
        out: list[list[tuple[int, int]]] = [[] for _ in texts]
        if not units:
            return out
        # Câu giống hệt nhau (tin cùng công ty hay lặp mô tả) chỉ chạy mô hình một lần.
        first: dict[tuple[str, ...], int] = {}
        uniq = []
        for u in units:
            key = tuple(u["tokens"])
            if key not in first:
                first[key] = len(uniq)
                uniq.append(u)
        budget = int(os.getenv("JOBLENS_BATCH_TOKENS", "0"))
        uniq_tags = predict(self.model, self.tok, prepare(uniq), self.max_len, self.device,
                            batch_tokens=budget)
        tags = [uniq_tags[first[tuple(u["tokens"])]] for u in units]
        for (i, base, toks), t in zip(where, tags, strict=True):
            out[i] += [(base + s, base + e) for s, e in bio_spans(toks, t)]
        return out
