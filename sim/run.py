"""Sinh hồ sơ người tìm việc ảo cho mô phỏng gợi ý việc làm (đủ ba kịch bản low / mid / high).

    uv run python -m sim.market                                   # bảng thị trường từ Tinix (chạy một lần)
    uv run python -u -m sim.run --n 500 --out data/sim/run1      # sinh + kiểm định, ba kịch bản
    uv run python -u -m sim.run --n 500 --llm none                # chỉ khung + kiểm định, không gọi LLM

Kết quả trong --out/<kịch bản>/: personas.jsonl, rejected.jsonl, validation_report.md; --out/summary.md tóm tắt.
Chạy lại cùng --out thì dùng lại phần LLM đã có trong llm_cache.jsonl.
Đây là dữ liệu MÔ PHỎNG: kết quả chạy trên nó cho biết code chạy và hiệu chỉnh đúng, không cho biết người thật hành
xử như thế.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from sim import llm
from sim.market import MARKET, load_market
from sim.params import PARAMS, SCENARIOS, load_params, params_hash, resolve
from sim.skeleton import assign_funnel, sample_pool, skeleton_for_llm
from sim.validate import anchor_comparisons, joint_checks, marginal_checks, near_duplicates
from tinix.common import ROOT, SEED

SC_OFFSET = {"low": 1, "mid": 2, "high": 3}


def jl_write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")


def jl_read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def draw_pool(r, m, v, n_pool: int, n: int, seed0: int, prefix: str):
    """Lấy kho khung; nếu n khung đầu lệch ngưỡng thì lấy lại với seed khác (tối đa resample_max_tries lần)."""
    tries = []
    for t in range(v["resample_max_tries"]):
        seed = seed0 + 1000 * t
        pool, rej = sample_pool(r, m, n_pool, seed, prefix)
        checks = marginal_checks(pool[:n], r, m, v)
        tries.append({"seed": seed, "failed": [c["check"] for c in checks if not c["pass"]]})
        if all(c["pass"] for c in checks):
            break
    return pool, rej, checks, tries


def llm_one(client, x, m, rng_seed):
    rng = np.random.default_rng(rng_seed)
    temperature = float(rng.uniform(0.7, 1.0))
    llm_seed = int(rng.integers(0, 2**31 - 1))
    sk = skeleton_for_llm(x)
    hint = m["skill_vocab"].get(x["industry"], [])[:30]
    if x["previous_industry"]:
        hint = hint + [s for s in m["skill_vocab"].get(x["previous_industry"], [])[:10] if s not in hint]
    out = {"persona_id": x["persona_id"], "temperature": round(temperature, 3), "llm_seed": llm_seed}
    try:
        e = llm.enrich(client, sk, hint, temperature, llm_seed, x["persona_id"])
        rv = llm.review(client, sk, x["market_median_vnd"], e, llm_seed, x["persona_id"])
        out.update({"enrichment": e, "review": rv, "temperature_applied": client.temperature_ok})
    except Exception as ex:  # noqa: BLE001  ghi lỗi để lần chạy sau thử lại
        out["error"] = str(ex)[:300]
    return out


def judge(x: dict, c: dict) -> list[str]:
    hard, soft = llm.code_checks(c["enrichment"], x)
    c["code_soft_issues"] = soft
    reasons = [f"code: {h}" for h in hard]
    if c["review"]["severity"] == "high":
        reasons.append("review high: " + "; ".join(c["review"]["issues"])[:400])
    return reasons


def run_scenario(sc: str, args, p: dict, m: dict) -> dict:
    r, v = resolve(p, sc), p["validation"]
    out = Path(args.out) / sc
    out.mkdir(parents=True, exist_ok=True)
    n = args.n
    t0 = time.time()
    pool, sk_rej, sk_checks, tries = draw_pool(r, m, v, math.ceil(n * 1.4), n, SEED + SC_OFFSET[sc], sc)
    print(f"[{sc}] kho {len(pool)} khung, lấy lại {len(tries) - 1} lần, loại {len(sk_rej)} khung", flush=True)
    rejected = [dict(x, scenario=sc) for x in sk_rej]

    if args.llm == "none":
        jl_write(out / "skeletons.jsonl", pool[:n])
        jl_write(out / "rejected.jsonl", rejected)
        info = {
            "scenario": sc,
            "n": n,
            "llm": False,
            "skeleton_checks": sk_checks,
            "tries": tries,
            "n_skel_rej": len(sk_rej),
        }
        write_report(out / "validation_report.md", info, r, m, p, pool[:n], args)
        return info

    budget = llm.Budget(args.model, args.budget, out / "llm_usage.jsonl")
    client = llm.Client(args.model, budget)
    cache_path = out / "llm_cache.jsonl"
    cache = {c["persona_id"]: c for c in jl_read(cache_path) if "error" not in c}

    def status():
        acc, rej = [], []
        for x in pool:
            c = cache.get(x["persona_id"])
            if c is None:
                break  # giữ đúng thứ tự kho: chỉ xét phần đầu đã có kết quả liên tục
            reasons = judge(x, c)
            (rej if reasons else acc).append((x, c, reasons))
        drop, disp, exact = near_duplicates([dict(x, enrichment=c["enrichment"]) for x, c, _ in acc], args.dup)
        dup = [acc[i] for i in drop]
        acc = [a for i, a in enumerate(acc) if i not in set(drop)]
        return acc, rej, dup, disp, exact

    pos = 0
    while True:
        acc, rej, dup, disp, exact = status()
        if len(acc) >= n or budget.exceeded():
            break
        while pos < len(pool) and pool[pos]["persona_id"] in cache:
            pos += 1
        if pos >= len(pool):
            print(f"[{sc}] hết kho khung ({len(acc)}/{n} hồ sơ đạt)", flush=True)
            break
        need = math.ceil((n - len(acc)) * 1.1) + 2
        batch = pool[pos : pos + need]
        with ThreadPoolExecutor(args.workers) as ex, open(cache_path, "a", encoding="utf-8") as f:
            futs = [ex.submit(llm_one, client, x, m, [SEED, SC_OFFSET[sc], *x["seed"]]) for x in batch]
            for k, fu in enumerate(as_completed(futs), 1):
                c = fu.result()
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
                if "error" in c:
                    print(f"[{sc}] lỗi {c['persona_id']}: {c['error'][:120]}", flush=True)
                    if "HTTP 401" in c["error"] or "HTTP 429" in c["error"]:
                        raise SystemExit("Dừng: lỗi khóa hoặc bị giới hạn tốc độ")
                else:
                    cache[c["persona_id"]] = c
                if k % 50 == 0:
                    print(f"[{sc}] {k}/{len(batch)} · {budget.spent:.3f} USD · {time.time() - t0:.0f}s", flush=True)
        pos += len(batch)

    acc = acc[:n]
    personas = []
    for x, c, _ in acc:
        rec = {k: v_ for k, v_ in x.items() if k != "seed"}
        personas.append(
            {
                "persona_id": x["persona_id"],
                "scenario": sc,
                "skeleton": rec,
                "enrichment": c["enrichment"],
                "review": {**c["review"], "code_soft_issues": c["code_soft_issues"]},
                "provenance": {
                    "seed": x["seed"],
                    "llm_seed": c["llm_seed"],
                    "temperature": c["temperature"],
                    "temperature_applied": c["temperature_applied"],
                    "model": args.model,
                    "prompt_version": llm.PROMPT_VERSION,
                    "params_sha": params_hash(),
                    "market": str(MARKET.relative_to(ROOT)),
                    "tinix_snapshot": p["config"]["tinix_snapshot"],
                },
            }
        )
    # xác suất phễu do code tính, sau khi đã có apply_style
    tmp = [dict(pp["skeleton"], enrichment=pp["enrichment"]) for pp in personas]
    assign_funnel(tmp, r)
    for pp, t in zip(personas, tmp, strict=True):
        pp["funnel"] = t["funnel"]
    for x, c, reasons in rej:
        rejected.append(
            {"persona_id": x["persona_id"], "scenario": sc, "stage": "llm", "reasons": reasons, "review": c["review"]}
        )
    for x, _, _ in dup:
        rejected.append(
            {
                "persona_id": x["persona_id"],
                "scenario": sc,
                "stage": "near_duplicate",
                "reasons": [f"cosine >= {args.dup}"],
            }
        )
    jl_write(out / "personas.jsonl", personas)
    jl_write(out / "rejected.jsonl", rejected)

    flat = [pp["skeleton"] for pp in personas]
    n_llm = len(acc) + len(rej) + len(dup)
    info = {
        "scenario": sc,
        "n": len(personas),
        "llm": True,
        "skeleton_checks": sk_checks,
        "tries": tries,
        "n_skel_rej": len(sk_rej),
        "final_checks": marginal_checks(flat, r, m, v) if flat else [],
        "joint": joint_checks(flat, r) if flat else {},
        "n_llm": n_llm,
        "n_llm_rej": len(rej),
        "n_dup": len(dup),
        "dispersion": disp,
        "exact_dup_bios": exact,
        "usd": budget.spent,
        "temperature_applied": client.temperature_ok,
        "soft": sum(bool(pp["review"]["code_soft_issues"]) for pp in personas),
        "review_medium": sum(pp["review"]["severity"] == "medium" for pp in personas),
        "rej_reasons": [x["reasons"] for x in rejected if x.get("stage") == "llm"][:15],
        "seconds": time.time() - t0,
    }
    write_report(out / "validation_report.md", info, r, m, p, flat, args)
    print(
        f"[{sc}] {len(personas)} hồ sơ, loại LLM {len(rej)}, gần trùng {len(dup)}, {budget.spent:.3f} USD", flush=True
    )
    return info


def _checks_md(checks: list[dict]) -> list[str]:
    rows = ["| Kiểm tra | Quan sát | Mục tiêu | Thống kê | Ngưỡng | Đạt |", "|---|---|---|---|---|---|"]
    for c in checks:
        rows.append(
            f"| {c['check']} | {json.dumps(c['observed'], ensure_ascii=False)} | {json.dumps(c['target'], ensure_ascii=False)} "
            f"| {c['stat']} | {c['threshold']} | {'có' if c['pass'] else '**không**'} |"
        )
    return rows


def write_report(path: Path, info: dict, r: dict, m: dict, p: dict, flat: list[dict], args) -> None:
    sc = info["scenario"]
    L = [f"# Báo cáo kiểm định – kịch bản {sc}", ""]
    L.append(
        f"Dữ liệu MÔ PHỎNG. Lệnh: `{args.cmd}`. Tham số `sim/params.yaml` (sha {params_hash()}), bảng thị trường "
        f"từ Tinix `{p['config']['tinix_snapshot']}` năm {m['years']}, seed gốc {SEED}+{SC_OFFSET[sc]}."
    )
    L += ["", "## Tham số của kịch bản", "", "| Tham số | Giá trị |", "|---|---|"]
    for k in (
        "actively_seeking",
        "click_rate",
        "view_to_apply",
        "apply_to_interview",
        "interview_to_hire",
        "urban_share",
        "unemployed_multiplier",
    ):
        L.append(f"| {k} | {r[k]} |")
    L += ["", f"## Kiểm định khung (trước LLM, {args.n} khung đầu của kho)", ""]
    L.append(f"Số lần lấy lại kho: {len(info['tries']) - 1}; khung bị loại vì vi phạm luật: {info['n_skel_rej']}.")
    L += [""] + _checks_md(info["skeleton_checks"])
    if info.get("llm"):
        L += ["", f"## Kiểm định lô cuối ({info['n']} hồ sơ)", ""] + _checks_md(info["final_checks"])
        rate = info["n_llm_rej"] / max(info["n_llm"], 1)
        lo, hi = p["validation"]["review_rejection_expected"]
        L += [
            "",
            "## LLM, trùng lặp, độ phân tán",
            "",
            f"- Hồ sơ đã qua LLM: {info['n_llm']}; bị loại (lỗi code cứng hoặc rà soát severity=high): {info['n_llm_rej']} "
            f"({rate:.1%}; kỳ vọng {lo:.0%}–{hi:.0%}{'' if lo <= rate <= hi else ', **ngoài khoảng kỳ vọng**'}).",
            f"- Giữ lại nhưng rà soát severity=medium: {info['review_medium']}; có cảnh báo mềm của code: {info['soft']}.",
            f"- Gần trùng (cosine TF-IDF ký tự ≥ {args.dup}) bị loại: {info['n_dup']}; bio trùng hệt trong lô cuối: {info['exact_dup_bios']}.",
            f"- Độ phân tán (1 − cosine trung bình, TF-IDF ký tự, proxy cho embedding): {info['dispersion']:.3f}.",
            f"- Mô hình {args.model}; temperature {'có' if info['temperature_applied'] else '**không**'} được áp dụng "
            "(mô hình không nhận tham số này; độ đa dạng dựa vào seed và khung).",
            f"- Chi phí ước {info['usd']:.3f} USD; thời gian {info['seconds']:.0f} giây.",
        ]
        if info["rej_reasons"]:
            L += ["", "Ví dụ lý do loại:", ""] + [f"- {'; '.join(x)[:300]}" for x in info["rej_reasons"][:8]]
        j = info["joint"]
        L += [
            "",
            "## Phân phối đồng thời tuổi × học vấn × cấp bậc",
            "",
            f"- Ô bất khả (kinh nghiệm > tuổi − tuổi tốt nghiệp): {len(j['impossible_age_edu_exp'])}.",
            f"- Quản lý/giám đốc chỉ có THPT: {j['manager_director_thpt'] or 0} (hiếm nhưng có thật; theo dõi).",
            f"- Số ô khác rỗng: {j['n_cells']}. Mười hai ô lớn nhất:",
            "",
            "| Tuổi | Học vấn | Cấp | n |",
            "|---|---|---|---|",
        ] + [f"| {a} | {e} | {lv} | {c} |" for (a, e, lv), c in j["top_cells"]]
    if flat:
        L += [
            "",
            "## So với số toàn lực lượng lao động (lệch là do tái trọng số, có chủ ý)",
            "",
            "| Tham số | Lô / Tinix | Đối chiếu | Bậc |",
            "|---|---|---|---|",
        ]
        for a in anchor_comparisons(flat, r, m, p):
            L.append(f"| {a['parameter']} | {a['batch']} | {a['labour_force']} | {a['tier']} |")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def evidence_md(p: dict) -> list[str]:
    L = ["| Tham số | Giá trị | Bậc | Nguồn / ghi chú |", "|---|---|---|---|"]
    for k, e in p["evidence"].items():
        L.append(
            f"| {k} | {json.dumps(e['value'], ensure_ascii=False)} | {e['tier']} | {e.get('source', '')} {e.get('note', '')} |"
        )
    L += [
        "",
        "Giả định (ASSUMPTION) và tham số theo kịch bản:",
        "",
        "| Tham số | low / mid / high | Bậc | Ghi chú |",
        "|---|---|---|---|",
    ]
    for group in ("scenarios", "fixed"):
        for k, e in p[group].items():
            if not isinstance(e, dict) or "tier" not in e:
                continue
            if all(x in e for x in ("low", "mid", "high")) and not isinstance(e["mid"], dict):
                val = f"{e['low']} / {e['mid']} / {e['high']}"
            else:
                val = json.dumps(
                    {kk: vv for kk, vv in e.items() if kk not in ("tier", "note", "assumption", "source")},
                    ensure_ascii=False,
                )
            tag = "ASSUMPTION " if e.get("assumption") else ""
            scope = "kịch bản" if group == "scenarios" else "cố định = mid"
            L.append(f"| {k} | {val} | {tag}[{e['tier']}] | {scope}. {e.get('source', '')} {e.get('note', '')} |")
    return L


def write_summary(path: Path, infos: list[dict], p: dict, m: dict, args) -> None:
    L = ["# Hồ sơ người tìm việc ảo – tóm tắt", "", "## 1. Tóm tắt", ""]
    L.append(f"- Thị trường Việt Nam; nhóm: {p['config']['segment']}.")
    L.append(
        f"- Kịch bản: {', '.join(i['scenario'] for i in infos)}; {args.n} hồ sơ mỗi kịch bản; mô hình {args.model if args.llm != 'none' else 'không dùng LLM'}."
    )
    for i in infos:
        if i.get("llm"):
            fails = [c["check"] for c in i["final_checks"] if not c["pass"]]
            L.append(
                f"- {i['scenario']}: {i['n']} hồ sơ; loại LLM {i['n_llm_rej']}/{i['n_llm']} ({i['n_llm_rej'] / max(i['n_llm'], 1):.1%}); "
                f"gần trùng {i['n_dup']}; phân tán {i['dispersion']:.3f}; kiểm định biên không đạt: {fails or 'không có'}; {i['usd']:.2f} USD."
            )
        else:
            fails = [c["check"] for c in i["skeleton_checks"] if not c["pass"]]
            L.append(f"- {i['scenario']}: {i['n']} khung (không LLM); kiểm định biên không đạt: {fails or 'không có'}.")
    L.append(
        "- Kết quả mô phỏng chỉ cho thấy code chạy và hiệu chỉnh khớp tham số; không cho thấy người thật hành xử như vậy."
    )
    L += ["", "## 2. Căn cứ đã dùng", ""] + evidence_md(p)
    L += ["", "Bảng thị trường [C] dựng từ tin Tinix (phía cầu, lương chào), xem `data/sim/market.json`.", ""]
    L += ["## 3. Nhật ký mâu thuẫn", ""] + CONFLICTS(m)
    L += ["", "## 4. Danh sách còn thiếu", ""] + GAPS
    L += ["", "## 5. File đầu ra", ""]
    for i in infos:
        d = Path(args.out) / i["scenario"]
        files = (
            ["personas.jsonl", "rejected.jsonl", "validation_report.md"]
            if i.get("llm")
            else ["skeletons.jsonl", "rejected.jsonl", "validation_report.md"]
        )
        L.append(f"- `{d.as_posix()}/`: " + ", ".join(files))
    L += ["", "## 6. Hạn chế", ""] + LIMITS
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def CONFLICTS(m: dict) -> list[str]:  # noqa: N802
    s = m["salary"]
    it01 = s["ind|level|band"].get("it|staff|0-1", {}).get("median_mvnd")
    return [
        "| Chỗ lệch | Nguồn | Nguyên nhân có thể | Cách mang tiếp |",
        "|---|---|---|---|",
        '| Tỉ lệ chủ động tìm việc 0,42 và 0,281 | Navigos 2025 [B]; khảo sát khác [B] | Mẫu tự chọn khác nhau, định nghĩa "chủ động" khác | Khoảng 0,28–0,42 thành ba kịch bản |',
        "| Phi chính thức 0,62–0,69 | NSO / ILO [A] | Định nghĩa khác | Giữ khoảng; chưa dùng trong bộ sinh |",
        f"| Thu nhập: NSO trung bình 9,0 tr [A] và Tinix trung vị lương chào cấp nhân viên {s['level']['staff']['median_mvnd']} tr [C] | NSO, Tinix | Thu nhập thực của mọi lao động so với khoảng lương chào trong tin đăng (thường là trần cao hơn), khác năm | Lương kỳ vọng neo theo Tinix (thị trường người tìm việc nhìn thấy); ghi rõ |",
        f'| IT mới vào nghề: TopCV 2024 11 tr [B]; ICT 14,3 tr [D, UNVERIFIED]; Tinix IT nhân viên 0–1 năm {it01} tr [C] | TopCV, Vietnam Briefing, Tinix | Năm khác, "mới tuyển" khác "0–1 năm yêu cầu", lương chào khác lương nhận | Dùng Tinix, giữ hai số kia để đối chiếu |',
        f"| Tin cần 1–3 năm: APCDA 0,5547 [B]; Tinix {m['posted_exp_share']['1-3']:.3f} [C] | APCDA, Tinix | Tinix đếm cả biên 1 và 3 năm; mẫu khác | Không dùng trực tiếp; chỉ đối chiếu |",
        "| P(gap > 0,25) = 0,35 là kỳ vọng tăng lương khi nhảy việc so với lương hiện tại | Robert Walters 2026 [B] | Bộ sinh áp lên trung vị thị trường cho mọi tình trạng (kể cả mới ra trường, thất nghiệp) | ASSUMPTION; trung bình gap 0,10–0,20 |",
        "| Tỉ lệ đại học: lô 0,4–0,6 so với 0,136 của lực lượng lao động | NSO [A]; tái trọng số [C] | Người dùng nền tảng học vấn cao hơn | Có chủ ý; ba mức tái trọng số |",
        "| Tên kỹ năng: ESCO/O*NET (đặc tả) và cách viết trong tin Việt Nam | Đặc tả; Tinix | Bộ gợi ý đọc văn bản tin tiếng Việt | LLM ưu tiên cách viết trong tin khi trùng kỹ năng |",
    ]


GAPS = [
    "| Tham số | Hiện tại | Cách hiệu chỉnh |",
    "|---|---|---|",
    "| click_rate (hiển thị → nhấp) | ASSUMPTION 0,02 / 0,05 / 0,10 | Pilot A/B hoặc log của đối tác nền tảng |",
    "| view → apply, apply → interview, interview → hire | [F] Mỹ, ×2/3..×4/3 | Log nền tảng Việt Nam; phỏng vấn nhà tuyển dụng |",
    "| Tái trọng số (thành thị, tuổi, học vấn, hệ số thất nghiệp) | ASSUMPTION ba mức | Thống kê người dùng của nền tảng; bộ CV công khai |",
    "| Tỉ lệ người chuyển ngành, thất nghiệp ≥ 25 tuổi | ASSUMPTION | Bảng NSO theo tuổi; khảo sát 20–30 người tìm việc |",
    "| Số phiên/tuần, phút/phiên, kênh tìm việc | ASSUMPTION | Phỏng vấn 20–30 người tìm việc; log nền tảng |",
    "| Mức tăng sau Tết | Định tính [B], độ lớn ASSUMPTION | Google Trends / log nền tảng theo tuần |",
    "| Hệ số theo kiểu nộp và mức gấp | ASSUMPTION | Log nộp hồ sơ |",
    "| Thu nhập Q1/2026, tỉ lệ đại học, ICT 14,3 tr | Bản tóm tắt / đoạn trích | Đối chiếu bảng gốc NSO; tìm nguồn gốc của số ICT |",
]

LIMITS = [
    "- Lương thị trường, phân bố cấp bậc, ngành, tỉnh và từ vựng kỹ năng đều lấy từ tin đăng (phía cầu) của một nguồn (Tinix), không phải từ người tìm việc.",
    "- Phễu dùng số của Mỹ [F] và giả định; không dùng để kết luận về hành vi người Việt.",
    "- Phần chữ do LLM viết; bước rà soát cũng do LLM, nên lỗi chung của mô hình có thể lọt qua cả hai bước.",
    "- Mô hình không nhận temperature, nên yêu cầu temperature 0,7–1,0 của đặc tả không áp dụng được.",
    "- Độ phân tán đo bằng TF-IDF ký tự (proxy), chưa dùng embedding ngữ nghĩa.",
    "- Mọi kết quả chạy trên các hồ sơ này là kết quả mô phỏng, chỉ cho thấy code chạy và hiệu chỉnh khớp tham số.",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS), choices=SCENARIOS)
    ap.add_argument("--n", type=int, default=300, help="số hồ sơ mỗi kịch bản")
    ap.add_argument("--out", default=str(ROOT / "data" / "sim" / "run"))
    ap.add_argument("--llm", choices=["openai", "none"], default="openai")
    ap.add_argument("--model", default="gpt-6-luna")
    ap.add_argument("--budget", type=float, default=2.0, help="USD tối đa mỗi kịch bản")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dup", type=float, default=None, help="ngưỡng cosine gần trùng (mặc định: params mid)")
    args = ap.parse_args()
    p = load_params(PARAMS)
    args.dup = args.dup or p["fixed"]["near_duplicate_cosine"]["mid"]
    args.cmd = "uv run python -u -m sim.run " + " ".join(
        [
            f"--n {args.n}",
            f"--out {Path(args.out).as_posix()}",
            f"--llm {args.llm}",
            f"--model {args.model}",
            "--scenarios",
            *args.scenarios,
        ]
    )
    m = load_market()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    infos = [run_scenario(sc, args, p, m) for sc in args.scenarios]
    write_summary(Path(args.out) / "summary.md", infos, p, m, args)
    print(f"→ {Path(args.out) / 'summary.md'}")


if __name__ == "__main__":
    main()
