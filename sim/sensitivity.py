"""Độ nhạy của mô phỏng (đăng ký trước: results.md, 2026-12-12).

    uv run python -u -m sim.sensitivity run --workers 3    # 16 biến thể của kịch bản mid, chạy song song
    uv run python -u -m sim.sensitivity summary            # gộp thành bảng và phân loại nhận định

Mỗi biến thể đổi MỘT giả định của mục `interaction` (hoặc tỉ lệ nhấp của kịch bản) sang mức low hoặc high của nó,
hiệu chỉnh lại từ đầu, cùng hồ sơ, cùng seed. Một nhận định là "vững" nếu cùng chiều và CI không chứa 0 ở mọi biến
thể qua kiểm tra hợp lý, "phần lớn" nếu ở ít nhất 75% biến thể đó, còn lại là "phụ thuộc giả định".
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sim.params import load_params
from tinix.common import ROOT

SCENARIO = "mid"
SYSTEMS = ["bm25", "tfidf", "tfidf+ngành+tỉnh", "tfidf+ngành+tỉnh+lương"]
METRICS = {"d_applies_per_user": "hồ sơ nộp/người", "d_hires_per_100": "được nhận/100 người"}


def variants() -> dict[str, str]:
    p = load_params()
    ip, sc = p["interaction"], p["scenarios"]
    out = {}
    for key, short in (
        ("relevance_gamma", "gamma"),
        ("fit_floor", "floor"),
        ("salary_exponent", "salexp"),
        ("salary_unknown_factor", "salunk"),
        ("other_province_factor", "prov"),
    ):
        out[f"{short}_lo"] = f"{key}={ip[key]['low']}"
        out[f"{short}_hi"] = f"{key}={ip[key]['high']}"
    other = ip["industry_factor"]["other"]  # khoảng ±0,2
    out["ind_lo"], out["ind_hi"] = f"industry_factor.other={other - 0.2:g}", f"industry_factor.other={other + 0.2:g}"
    out["level_lo"], out["level_hi"] = "level_scale=0.5", "level_scale=1.5"  # khoảng ±50%
    out["click_lo"] = f"click_rate={sc['click_rate']['low']}"
    out["click_hi"] = f"click_rate={sc['click_rate']['high']}"
    return out


def run(run_dir: Path, workers: int, only: list[str] | None, force: bool = False) -> None:
    log_dir = run_dir.parent / "sens_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ | {"PYTHONIOENCODING": "utf-8"}
    todo = {k: v for k, v in variants().items() if not only or k in only}
    if not force:  # biến thể đã có kết quả thì bỏ qua (chạy lại được sau khi dừng giữa chừng)
        done = [k for k in todo if (run_dir / "sens" / k / "results.json").exists()]
        todo = {k: v for k, v in todo.items() if k not in done}
        if done:
            print(f"bỏ qua {len(done)} biến thể đã có kết quả: {', '.join(done)}", flush=True)

    def one(item: tuple[str, str]) -> str:
        name, spec = item
        cmd = [sys.executable, "-u", "-m", "sim.interact", "--run", str(run_dir), "--scenarios", SCENARIO]
        cmd += ["--out-name", f"sens/{name}", "--set", spec]
        t0 = time.time()
        with open(log_dir / f"{name}.log", "w", encoding="utf-8") as f:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=ROOT).returncode
        msg = f"{name} ({spec}): mã thoát {rc}, {time.time() - t0:.0f}s"
        print(msg, flush=True)
        return msg

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo.items()))


def _fmt(d: list[float] | None) -> str:
    return "–" if d is None else f"{d[0]:+.2f} [{d[1]:+.2f}; {d[2]:+.2f}]"


def summary(run_dir: Path, base_name: str) -> None:
    rows = {}
    base = run_dir / base_name / "results.json"
    if base.exists():
        rows["(gốc, mức mid)"] = ("–", json.loads(base.read_text(encoding="utf-8")))
    for name, spec in variants().items():
        f = run_dir / "sens" / name / "results.json"
        if f.exists():
            rows[name] = (spec, json.loads(f.read_text(encoding="utf-8")))
    systems = [s for s in SYSTEMS if any(s in r["tables"][SCENARIO] for _, r in rows.values())]
    L = [
        "# Độ nhạy của mô phỏng (kịch bản mid)",
        "",
        "Dữ liệu MÔ PHỎNG. Mỗi dòng đổi một giả định, hiệu chỉnh lại từ đầu. Δ so với tfidf+ngành, CI95 bootstrap ghép"
        " cặp theo người. Đăng ký trước: `experiments/results.md` 2026-12-12.",
    ]
    counts: dict[tuple[str, str], list[int]] = {}
    n_ok = 0
    for metric, label in METRICS.items():
        L += ["", f"## Δ {label}", ""]
        L.append("| Biến thể | Giả định | Trang/phiên | Hợp lý | " + " | ".join(systems) + " |")
        L.append("|---" * (4 + len(systems)) + "|")
        for name, (spec, r) in rows.items():
            t = r["tables"][SCENARIO]
            hires = {k: v["hires_per_100"] for k, v in t.items()}
            ok = max(hires, key=hires.get) == "oracle" and min(hires, key=hires.get) == "random"
            cells = [_fmt(t[s].get(metric)) if s in t else "–" for s in systems]
            pages = r.get("pages_per_session", {}).get(SCENARIO, "–")
            L.append(f"| {name} | {spec} | {pages} | {'đạt' if ok else '**không**'} | " + " | ".join(cells) + " |")
            if name.startswith("("):
                continue
            if metric == "d_applies_per_user":
                n_ok += ok
            if not ok:
                continue
            for s in systems:
                d = t.get(s, {}).get(metric)
                c = counts.setdefault((s, metric), [0, 0, 0])  # [cao hơn có ý nghĩa, thấp hơn có ý nghĩa, số biến thể]
                if d is None:
                    continue
                c[2] += 1
                c[0] += d[1] > 0
                c[1] += d[2] < 0
    L += ["", f"## Phân loại nhận định ({n_ok}/{len(rows) - ('(gốc, mức mid)' in rows)} biến thể qua kiểm tra hợp lý)"]
    L += ["", "| Hệ so với tfidf+ngành | Chỉ số | Cao hơn rõ | Thấp hơn rõ | Phân loại |", "|---|---|---|---|---|"]
    for (s, metric), (hi, lo, n) in counts.items():
        best, word = (hi, "cao hơn") if hi >= lo else (lo, "thấp hơn")
        if n and best == n:
            verdict = f"vững: {word}"
        elif n and best >= 0.75 * n:
            verdict = f"phần lớn: {word}"
        else:
            verdict = "phụ thuộc giả định"
        L.append(f"| {s} | {METRICS[metric]} | {hi}/{n} | {lo}/{n} | {verdict} |")
    out = run_dir / "sens" / "summary.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"→ {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["run", "summary", "list"])
    ap.add_argument("--run", default=str(ROOT / "data" / "sim" / "run1"))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only", nargs="*", help="chỉ chạy các biến thể này")
    ap.add_argument("--force", action="store_true", help="chạy lại cả biến thể đã có kết quả")
    ap.add_argument("--base", default="interact_geo", help="kết quả gốc để đặt lên đầu bảng")
    a = ap.parse_args()
    if a.stage == "list":
        for k, v in variants().items():
            print(k, v)
    elif a.stage == "run":
        run(Path(a.run), a.workers, a.only, a.force)
    else:
        summary(Path(a.run), a.base)


if __name__ == "__main__":
    main()
