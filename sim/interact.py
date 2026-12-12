"""Mô phỏng người tìm việc ảo dùng các bộ gợi ý Tinix (đăng ký trước: results.md, 2026-12-11).

    uv run python -u -m sim.interact --run data/sim/run1

Mỗi người ảo, mỗi tuần, vào trang một số phiên (Poisson theo số phiên/tuần trong hồ sơ). Mỗi phiên xem một số trang,
mỗi trang `page_size` tin chưa xem, theo thứ hạng của bộ gợi ý (kho: tin Tinix 2026, truy vấn: kỹ năng trong hồ sơ).
Với mỗi tin: nhấp → nộp → được phỏng vấn → được nhận. Người được nhận thì dừng tìm.

- Độ hợp giữa người và tin (code, mọi hệ số là ASSUMPTION trong params.yaml mục `interaction`): kỹ năng được nhắc trong
  tin, tên công việc giống vị trí muốn làm, lương chào so với lương mong muốn, cùng tỉnh, cấp bậc, ngành.
- Hiệu chỉnh: hằng số mỗi bước được chỉnh để trên hệ tham chiếu tỉ lệ các bước bằng giá trị của kịch bản (nộp/nhấp
  lấy từ `interaction.calibration_targets`). Số trang mỗi phiên được chỉnh để người chủ động tìm việc nộp trung bình
  `weekly_applications_active` hồ sơ mỗi tuần trên hệ tham chiếu. Mỗi lượt hiển thị được gán trọng số bằng xác suất
  người dùng chưa được nhận trước lượt đó, nên đích tính cho số thực tế sau khi người được nhận rời trang (sửa
  2026-12-12). Các hệ khác chỉ có nghĩa khi so với hệ tham chiếu.
- `--set khoá=giá_trị` đổi một giả định (chạy độ nhạy, xem sim/sensitivity.py).
- Số ngẫu nhiên chung: cùng (lần lặp, người, tin, bước) thì cùng số ngẫu nhiên ở mọi hệ, nên chênh lệch giữa hệ đến từ
  thứ hạng chứ không từ may rủi.
- Hệ "oracle" xếp theo chính độ hợp của mô phỏng trên tập ứng viên gộp, sau đó nối phần còn lại của danh sách hệ
  tham chiếu: dùng để kiểm tra mô phỏng, không phải một hệ thật.
Kết quả là MÔ PHỎNG: cho biết các hệ khác nhau thế nào dưới các giả định trên, không cho biết người thật hành xử ra sao.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sim.market import exp_years, level_of
from sim.params import SCENARIOS, load_params, params_hash, resolve
from tinix.common import ROOT, SEED, TINIX, load, norm_title, unflatten
from tinix.reco import BM25, CHOICE, GEO_CHOICE, POOL_YEAR, GeoPay, SkillIdf, Tfidf

LEVEL_RANK = {"intern": 0, "staff": 1, "specialist": 2, "lead": 2, "manager": 3, "director": 4}
MASK = (1 << 64) - 1


def u01(rep: int, uid: int, job: int, stage: int) -> float:
    """Số ngẫu nhiên đều [0, 1) xác định bởi khóa (splitmix64), dùng chung cho mọi hệ."""
    x = ((((rep * 1_000_003 + uid) * 1_000_033 + job) * 8 + stage) + 0x9E3779B97F4A7C15) & MASK
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK
    x ^= x >> 31
    return (x >> 11) / float(1 << 53)


# ---------- kho tin ----------


class Pool:
    def __init__(self):
        cols = ["job_title", "job_description", "requirements", "salary_max_m", "salary_currency"]
        cols += ["salary_negotiable", "provinces", "position", "job_type_norm", "experience_raw"]
        df = load(cols)
        df = df[df["year"] == POOL_YEAR].reset_index(drop=True)
        self.n = len(df)
        body = (df["job_description"].map(unflatten) + "\n" + df["requirements"].map(unflatten)).tolist()
        self.text = body  # văn bản cho bộ gợi ý (giống tinix.reco: không có tên công việc)
        self.low = [f"{t}\n{b}".lower() for t, b in zip(df["job_title"].fillna(""), body, strict=True)]
        self.ind = df["industry_code"].to_numpy()
        self.title_tok = [set(norm_title(t).split()) for t in df["job_title"]]
        ok = (df["salary_currency"] == "VND") & df["salary_max_m"].between(1, 300)
        ok &= ~df["salary_negotiable"].fillna(False).astype(bool)
        self.pay = df["salary_max_m"].where(ok).to_numpy(dtype=float)
        self.prov = [set(p) if p is not None and len(p) else set() for p in df["provinces"]]
        self.remote = df["job_type_norm"].fillna("").str.contains("remote").to_numpy()
        self.level = [level_of(p, j) for p, j in zip(df["position"], df["job_type_norm"], strict=True)]
        self.req_exp = df["experience_raw"].map(exp_years).to_numpy(dtype=float)
        d = pd.read_parquet(TINIX / "skills_dict.parquet")
        dict_sk = dict(zip(d["id"], d["skills"], strict=True))
        self.sk = [list(dict_sk.get(i, [])) for i in df["id"]]
        self.sk_low = [{s.lower() for s in sk} for sk in self.sk]


# ---------- người ảo ----------


class User:
    def __init__(self, p: dict):
        k, e, f = p["skeleton"], p["enrichment"], p["funnel"]
        self.id = p["persona_id"]
        self.skills = [s["name"] for s in e["skills"]]
        self.sk_low = {s.lower() for s in self.skills}
        self.sk_re = [re.compile(r"(?<!\w)" + re.escape(s.lower()) + r"(?!\w)") for s in self.skills]
        self.roles = [set(norm_title(r).split()) for r in e["target_roles"]]
        self.ind, self.prev = k["industry"], k["previous_industry"]
        self.province, self.level, self.years = k["province"], k["job_level"], k["years_experience"]
        self.expect = k["salary_expectation_vnd"] / 1e6
        self.style = e["application_behavior"]["apply_style"]
        self.thr = e["application_behavior"]["applies_if_requirements_met_pct"] / 100
        self.p = f
        self.sessions = k["job_search"]["sessions_per_week"]
        self.active = k["search_mode"] == "actively_seeking"


class Behaviour:
    """Độ hợp và các xác suất chưa hiệu chỉnh cho cặp (người, tin); lưu đệm vì mọi hệ dùng chung."""

    def __init__(self, pool: Pool, ip: dict):
        self.pool, self.ip = pool, ip
        self.cache: dict[tuple[int, int], tuple[float, float, float, float]] = {}

    def factors(self, uid: int, u: User, j: int) -> tuple[float, float, float, float]:
        key = (uid, j)
        if key in self.cache:
            return self.cache[key]
        P, ip = self.pool, self.ip
        text = P.low[j]
        s_skill = sum(1 for rx in u.sk_re if rx.search(text)) / max(len(u.sk_re), 1)
        jt = P.title_tok[j]
        title = max((len(r & jt) / len(r | jt) for r in u.roles if r | jt), default=0.0)
        rel = 1 - (1 - s_skill) * (1 - title)
        cov = len(P.sk_low[j] & u.sk_low) / len(P.sk_low[j]) if P.sk_low[j] else s_skill
        pay = P.pay[j]
        if math.isnan(pay):
            f_sal = ip["salary_unknown_factor"]
        else:
            f_sal = 1.0 if pay >= u.expect else (pay / u.expect) ** ip["salary_exponent"]
        f_loc = 1.0 if (not P.prov[j] or u.province in P.prov[j] or P.remote[j]) else ip["other_province_factor"]
        lv = P.level[j]
        lf = ip["level_factor"]
        if lv is None:
            f_lvl = lf["unknown"]
        else:
            d = abs(LEVEL_RANK[lv] - LEVEL_RANK[u.level])
            f_lvl = lf["same"] if d == 0 else (lf["one_step"] if d == 1 else lf["two_plus"])
        inf = ip["industry_factor"]
        f_ind = inf["same"] if P.ind[j] == u.ind else (inf["previous"] if P.ind[j] == u.prev else inf["other"])
        fit = max(ip["fit_floor"], rel ** ip["relevance_gamma"]) * f_sal * f_loc * f_lvl * f_ind
        # nộp: ngưỡng lương cứng và ngưỡng đáp ứng yêu cầu theo kiểu nộp
        g = ip["gate_below_threshold"]
        if not math.isnan(pay) and pay < ip["salary_hard_floor"] * u.expect:
            a = 0.0
        else:
            gate = 1.0
            if u.style == "selective" and cov < u.thr:
                gate = g["selective"]
            elif u.style == "stretch_seeker" and cov < u.thr - g["stretch_slack"]:
                gate = g["stretch_seeker"]
            a = gate * (0.5 + 0.5 * rel)
        # phía nhà tuyển dụng
        req = P.req_exp[j]
        q = (0.3 + 0.7 * cov) * f_lvl
        if not math.isnan(req) and u.years < req:
            q *= ip["employer_under_experience_factor"]
        h = 0.5 + 0.5 * cov
        if not math.isnan(pay) and u.expect > 1.1 * pay:
            h *= ip["employer_over_salary_factor"]
        out = (fit, a, q, h)
        self.cache[key] = out
        return out


# ---------- bộ gợi ý ----------


def build_systems(pool: Pool, list_len: int) -> dict:
    ch = json.loads(CHOICE.read_text(encoding="utf-8"))
    ng = tuple(ch["tfidf_ngram"])
    k1 = float(ch["bm25"].split("k1=")[1].split(",")[0])
    b = float(ch["bm25"].split("b=")[1].rstrip(")"))
    beta = ch["beta"]
    tf = Tfidf(pool.text, ng)
    bm = BM25(pool.text, k1, b)
    si = SkillIdf(pool.sk)

    def top(sc: np.ndarray, uid: int) -> np.ndarray:
        rng = np.random.default_rng([SEED, 7, uid])
        s = sc + rng.random(len(sc)) * 1e-9  # phá hòa như tinix.reco
        idx = np.argpartition(-s, list_len)[:list_len]
        return idx[np.argsort(-s[idx])]

    def tf_ind(u: User, uid: int) -> np.ndarray:
        sc = tf.scores(u.skills)
        sc = sc / (sc.max() or 1.0) + beta * (pool.ind == u.ind)
        return top(sc, uid)

    systems = {
        "random": lambda u, uid: top(np.zeros(pool.n), uid),
        "skill-idf": lambda u, uid: top(si.scores(u.skills), uid),
        "tfidf": lambda u, uid: top(tf.scores(u.skills), uid),
        "bm25": lambda u, uid: top(bm.scores(u.skills), uid),
        "tfidf+ngành": tf_ind,
    }
    chosen = {"tfidf_ngram": list(ng), "bm25": [k1, b], "beta": beta}
    if GEO_CHOICE.exists() and (gc := json.loads(GEO_CHOICE.read_text(encoding="utf-8")))["lam_p"] is not None:
        gp = GeoPay(pool.prov, pool.remote, pool.pay)

        def geo(lam_p: float, lam_s: float):
            def f(u: User, uid: int) -> np.ndarray:
                sc = tf.scores(u.skills)
                sc = sc / (sc.max() or 1.0) + beta * (pool.ind == u.ind)
                return top(gp.add(sc, u.province, u.expect, lam_p, lam_s), uid)

            return f

        systems["tfidf+ngành+tỉnh"] = geo(gc["lam_p"], 0.0)
        if gc["lam_s"]:
            systems["tfidf+ngành+tỉnh+lương"] = geo(gc["lam_p"], gc["lam_s"])
        chosen |= {"lam_p": gc["lam_p"], "lam_s": gc["lam_s"]}
    return systems, chosen


def oracle_lists(
    lists: dict[str, list[np.ndarray]], users: list[User], beh: Behaviour, k: int, list_len: int, ref: str
) -> list[np.ndarray]:
    """Xếp theo kỳ vọng độ hợp × nộp × phỏng vấn × nhận trên tập ứng viên gộp (top k của mọi hệ + k tin ngẫu nhiên),
    rồi nối phần còn lại của danh sách hệ tham chiếu để oracle không hết tin trước các hệ khác."""
    out = []
    for uid, u in enumerate(users):
        rng = np.random.default_rng([SEED, 9, uid])
        cand = set(rng.choice(beh.pool.n, k, replace=False).tolist())
        for L in lists.values():
            cand.update(L[uid][:k].tolist())
        cand = list(cand)
        val = np.array([np.prod(beh.factors(uid, u, j)) for j in cand])
        head = np.array(cand)[np.argsort(-val)]
        seen = set(head.tolist())
        rest = np.array([j for j in lists[ref][uid].tolist() if j not in seen], dtype=head.dtype)
        out.append(np.concatenate([head, rest])[:list_len])
    return out


# ---------- mô phỏng ----------


def sessions_of(u: User, uid: int, rep: int, weeks: int, floor: float) -> int:
    rng = np.random.default_rng([SEED, 11, rep, uid])
    return int(rng.poisson(max(u.sessions, floor), size=weeks).sum())


def impressions(L: np.ndarray, n_sessions: int, page: int, pages: int = 1) -> list[tuple[int, int]]:
    """(tin, thứ hạng trong trang): mỗi phiên xem `pages` trang liên tiếp của danh sách, mỗi trang `page` tin."""
    chunk = L[: n_sessions * pages * page]
    return [(int(j), r % page + 1) for r, j in enumerate(chunk)]


def pos_bias(rank: int) -> float:
    return 1.0 / math.log2(rank + 1)


def raw_rates(imps_by_user, users, beh) -> list[tuple[int, np.ndarray]]:
    """Theo người: ma trận (lượt hiển thị × 4) xác suất chưa nhân hằng số của nhấp, nộp, phỏng vấn, nhận."""
    out = []
    for uid, imps in imps_by_user:
        u, f = users[uid], users[uid].p
        rows = []
        for j, rank in imps:
            fit, a, q, h = beh.factors(uid, u, j)
            rows.append(
                (
                    f["p_impression_click"] * pos_bias(rank) * fit,
                    f["p_view_apply"] * a,
                    f["p_apply_interview"] * q,
                    f["p_interview_hire"] * h,
                )
            )
        out.append((uid, np.array(rows, dtype=float).reshape(-1, 4)))
    return out


def survival(X_list, c) -> np.ndarray:
    """Xác suất người dùng chưa được nhận trước mỗi lượt hiển thị (luật dừng khi được nhận), nối theo thứ tự X_list."""
    cc = np.asarray(c)
    parts = []
    for _, X in X_list:
        if not len(X):
            continue
        h = np.minimum(1, X * cc).prod(axis=1)
        parts.append(np.concatenate([[1.0], np.cumprod(1 - h)[:-1]]))
    return np.concatenate(parts) if parts else np.zeros(0)


def _solve(x: np.ndarray, w: np.ndarray, target: float) -> float:
    lo, hi = 0.0, 1.0
    while np.average(np.minimum(1, hi * x), weights=w) < target and hi < 1e7:
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        if np.average(np.minimum(1, mid * x), weights=w) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _chain(X: np.ndarray, w: np.ndarray, targets: tuple[float, float, float, float]) -> tuple[float, ...]:
    c = []
    for k in range(4):
        ck = _solve(X[:, k], w, targets[k])
        c.append(ck)
        w = w * np.minimum(1, ck * X[:, k])
    return tuple(c)


def calibrate(X_list, r, click_to_apply: float, stop: bool = True, max_iter: int = 20, tol: float = 0.005):
    """Hằng số c1..c4 để trên hệ tham chiếu CTR, nộp/nhấp, phỏng vấn/nộp, nhận/phỏng vấn bằng đích.

    stop=True: mỗi lượt có trọng số bằng xác suất chưa được nhận trước đó; lặp đến khi c đổi < tol (tương đối).
    """
    X = np.vstack([x for _, x in X_list])
    tg = (r["click_rate"], click_to_apply, r["apply_to_interview"], r["interview_to_hire"])
    c = _chain(X, np.ones(len(X)), tg)
    if stop:
        for _ in range(max_iter):
            c_new = _chain(X, survival(X_list, c), tg)
            done = max(abs(a / b - 1) for a, b in zip(c_new, c, strict=True)) < tol
            c = c_new
            if done:
                break
    return c


def weekly_applies_active(X_list, users, c, weeks: int, stop: bool = True) -> float:
    """Kỳ vọng số hồ sơ nộp mỗi tuần của người chủ động tìm việc trên hệ tham chiếu (có tính luật dừng nếu stop)."""
    cc = np.asarray(c)
    tot, n = 0.0, 0
    for uid, X in X_list:
        if not users[uid].active:
            continue
        n += 1
        if not len(X):
            continue
        P = np.minimum(1, X * cc)
        S = np.concatenate([[1.0], np.cumprod(1 - P.prod(axis=1))[:-1]]) if stop else np.ones(len(X))
        tot += float((S * P[:, 0] * P[:, 1]).sum())
    return tot / max(n, 1) / weeks


def calibrate_volume(L_ref, users, beh, r, tg: dict, sess, weeks: int, page: int, max_pages: int):
    """Số trang mỗi phiên để số hồ sơ nộp/tuần của người chủ động gần đích nhất; trả (trang, c, đạt).

    Hiệu chỉnh trên số phiên của mọi lần lặp (`sess[rep][uid]`), nên đích khớp với trung bình các lần lặp.
    """
    cache: dict[int, tuple] = {}

    def at(pages: int) -> tuple:
        if pages not in cache:
            imps = [
                (uid, impressions(L_ref[uid], s_rep[uid], page, pages)) for s_rep in sess for uid in range(len(users))
            ]
            X_list = raw_rates(imps, users, beh)
            c = calibrate(X_list, r, tg["click_to_apply"])
            cache[pages] = (c, weekly_applies_active(X_list, users, c, weeks))
            print(f"    {pages} trang/phiên: {cache[pages][1]:.2f} hồ sơ/tuần", flush=True)
        return cache[pages]

    target = tg["weekly_applications_active"]
    hi = 1
    while at(hi)[1] < target and hi < max_pages:
        hi = min(hi * 2, max_pages)
    lo = hi // 2 if hi > 1 else 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if at(mid)[1] < target:
            lo = mid
        else:
            hi = mid
    best = min((p for p in cache if lo <= p <= hi), key=lambda p: abs(cache[p][1] - target))
    return best, cache[best][0], cache[best][1]


def simulate(L: list[np.ndarray], users, beh, c, n_sess, page, rep, pages: int = 1) -> np.ndarray:
    """Kết quả theo người: [hiển thị, nhấp, nộp, phỏng vấn, được nhận, nộp vào tin độ phủ < 0,3]."""
    c1, c2, c3, c4 = c
    out = np.zeros((len(users), 6))
    for uid, u in enumerate(users):
        for j, rank in impressions(L[uid], n_sess[uid], page, pages):
            out[uid, 0] += 1
            fit, a, q, h = beh.factors(uid, u, j)
            if u01(rep, uid, j, 0) >= min(1, c1 * u.p["p_impression_click"] * pos_bias(rank) * fit):
                continue
            out[uid, 1] += 1
            if u01(rep, uid, j, 1) >= min(1, c2 * u.p["p_view_apply"] * a):
                continue
            out[uid, 2] += 1
            if beh.pool.sk_low[j] and len(beh.pool.sk_low[j] & u.sk_low) / len(beh.pool.sk_low[j]) < 0.3:
                out[uid, 5] += 1
            if u01(rep, uid, j, 2) >= min(1, c3 * u.p["p_apply_interview"] * q):
                continue
            out[uid, 3] += 1
            if u01(rep, uid, j, 3) < min(1, c4 * u.p["p_interview_hire"] * h):
                out[uid, 4] = 1
                break  # được nhận thì dừng tìm
    return out


def paired_ci(a: np.ndarray, b: np.ndarray, n_boot: int = 2000) -> tuple[float, float, float]:
    x = a - b
    rng = np.random.default_rng(SEED)
    boots = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(n_boot)]
    return float(x.mean()), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


def apply_overrides(ip: dict, r: dict, sets: list[str]) -> None:
    """`khoá=số`: click_rate (tỉ lệ của kịch bản), level_scale (nhân one_step và two_plus), khoá trong `interaction`
    (dùng dấu chấm cho khoá con, ví dụ industry_factor.other)."""
    for item in sets:
        key, val = item.split("=", 1)
        v = float(val)
        if key == "click_rate":
            r["click_rate"] = v
        elif key == "level_scale":
            ip["level_factor"] = dict(ip["level_factor"])
            for k in ("one_step", "two_plus"):
                ip["level_factor"][k] *= v
        elif "." in key:
            a, b = key.split(".", 1)
            if b not in ip[a]:
                raise KeyError(item)
            ip[a] = dict(ip[a]) | {b: v}
        else:
            if key not in ip or isinstance(ip[key], dict):
                raise KeyError(item)
            ip[key] = v


def run_scenario(sc: str, run_dir: Path, pool: Pool, systems: dict, p: dict, sets: list[str] | None = None) -> dict:
    t0 = time.time()
    r = dict(resolve(p, sc))
    ip = {k: (v["mid"] if isinstance(v, dict) and "mid" in v else v) for k, v in p["interaction"].items()}
    apply_overrides(ip, r, sets or [])
    tg = {k: v[sc] for k, v in p["interaction"]["calibration_targets"].items()}
    list_len = int(p["interaction"]["list_len"]["value"])
    users = [User(json.loads(x)) for x in (run_dir / sc / "personas.jsonl").read_text(encoding="utf-8").splitlines()]
    beh = Behaviour(pool, ip)
    lists = {name: [f(u, uid) for uid, u in enumerate(users)] for name, f in systems.items()}
    weeks, page, reps = int(ip["weeks"]), int(ip["page_size"]), int(ip["replications"])
    ref = ip["reference_system"]["value"]
    sess = [
        [sessions_of(u, uid, rep, weeks, ip["min_weekly_sessions"]) for uid, u in enumerate(users)]
        for rep in range(reps)
    ]
    max_pages = int(p["interaction"]["pages_per_session_max"]["value"])
    pages, c, wk = calibrate_volume(lists[ref], users, beh, r, tg, sess, weeks, page, max_pages)
    print(f"[{sc}] {pages} trang/phiên, {wk:.2f} hồ sơ/tuần (đích {tg['weekly_applications_active']})", flush=True)
    k_or = int(p["interaction"]["oracle_candidates"]["value"])
    lists["oracle"] = oracle_lists(lists, users, beh, k_or, list_len, ref)
    need = [max(sess[rep][uid] for rep in range(reps)) * pages * page for uid in range(len(users))]
    exhausted = {
        name: float(np.mean([need[uid] > len(L[uid]) for uid in range(len(users))])) for name, L in lists.items()
    }
    res = {}
    for name, L in lists.items():
        per_user = np.mean([simulate(L, users, beh, c, sess[rep], page, rep, pages) for rep in range(reps)], axis=0)
        shown = {int(j) for uid in range(len(users)) for j, _ in impressions(L[uid], sess[0][uid], page, pages)}
        top10_fit = np.mean(
            [np.mean([beh.factors(uid, u, int(j))[0] for j in L[uid][:10]]) for uid, u in enumerate(users)]
        )
        res[name] = {
            "per_user": per_user,
            "coverage": len(shown) / pool.n,
            "top10_fit": float(top10_fit),
            "exhausted": exhausted[name],
        }
        print(f"    {name}: {time.time() - t0:.0f}s", flush=True)
    print(f"[{sc}] {len(users)} người, {reps} lần lặp, {time.time() - t0:.0f}s", flush=True)
    return {
        "scenario": sc,
        "r": r,
        "ip": ip,
        "c": c,
        "res": res,
        "ref": ref,
        "n_users": len(users),
        "pages": pages,
        "weekly_active": wk,
        "targets": tg,
        "weeks": weeks,
        "active": [u.active for u in users],
        "sets": sets or [],
    }


def summarize(out: dict) -> dict:
    res, ref = out["res"], out["ref"]
    rows = {}
    for name, v in res.items():
        m = v["per_user"]
        imp, clk, app = m[:, 0].sum(), m[:, 1].sum(), m[:, 2].sum()
        rows[name] = {
            "hires_per_100": 100 * m[:, 4].mean(),
            "interviews_per_100": 100 * m[:, 3].mean(),
            "applies_per_user": m[:, 2].mean(),
            "share_any_apply": float((m[:, 2] > 0).mean()),
            "ctr": clk / imp if imp else 0.0,
            "apply_per_click": app / clk if clk else 0.0,
            "lowcov_apply_share": m[:, 5].sum() / app if app else 0.0,
            "top10_fit": v["top10_fit"],
            "coverage": v["coverage"],
            "exhausted": v["exhausted"],
            "applies_per_week_active": float(
                m[[u for u in range(len(m)) if out["active"][u]], 2].mean() / out["weeks"]
            ),
        }
        if name != ref:
            r0 = res[ref]["per_user"]
            rows[name]["d_hires_per_100"] = [100 * x for x in paired_ci(m[:, 4], r0[:, 4])]
            rows[name]["d_applies_per_user"] = list(paired_ci(m[:, 2], r0[:, 2]))
    return rows


def write_report(path: Path, outs: list[dict], tables: dict, p: dict, args) -> None:
    offline = {}
    f = ROOT / "data" / "eval" / "tinix_reco_test.json"
    if f.exists():
        offline = {k: v["ndcg@10"] for k, v in json.loads(f.read_text(encoding="utf-8")).items()}
    order = ["random", "skill-idf", "bm25", "tfidf", "tfidf+ngành", "tfidf+ngành+tỉnh", "tfidf+ngành+tỉnh+lương"]
    order = [k for k in order + ["oracle"] if k in tables[outs[0]["scenario"]]]
    L = ["# Mô phỏng người tìm việc ảo dùng bộ gợi ý", ""]
    L.append(
        f"Dữ liệu MÔ PHỎNG. Lệnh `{args.cmd}`; hồ sơ `{Path(args.run).as_posix()}`; kho tin Tinix {POOL_YEAR} "
        f"({p['config']['tinix_snapshot']}); tham số `sim/params.yaml` sha {params_hash()}; seed {SEED}. "
        f"Hệ tham chiếu để hiệu chỉnh: {outs[0]['ref']}. Đăng ký trước: `experiments/results.md` (2026-12-11, "
        "hiệu chỉnh lại 2026-12-12, sửa và độ nhạy 2026-12-12)."
    )
    if outs[0]["sets"]:
        L.append(f"\n**Biến thể độ nhạy:** {', '.join(outs[0]['sets'])} (các giả định khác giữ mức mid).")
    ip = outs[0]["ip"]
    L.append(
        f"\n{int(ip['weeks'])} tuần, trang {int(ip['page_size'])} tin, {int(ip['replications'])} lần lặp, "
        "số ngẫu nhiên chung giữa các hệ. Đích hiệu chỉnh lấy từ paper (bậc F): nộp/nhấp (Belot, Kircher, Muller 2019) "
        "và số hồ sơ nộp/tuần của người chủ động tìm việc (Faberman, Kudlyak 2019; Belot và cộng sự 2019)."
    )
    L += [
        "",
        "| Kịch bản | Nộp/nhấp (đích) | Hồ sơ/tuần người chủ động (đích) | Đạt trên hệ tham chiếu (kỳ vọng) | Trang/phiên |",
        "|---|---|---|---|---|",
    ]
    for o in outs:
        tg = o["targets"]
        L.append(
            f"| {o['scenario']} | {tg['click_to_apply']} | {tg['weekly_applications_active']} | {o['weekly_active']:.2f} | {o['pages']} |"
        )
    L += ["", "## Kiểm tra mô phỏng", ""]
    L.append("Số thực tế trên hệ tham chiếu (trung bình các lần lặp, có luật dừng khi được nhận) so với đích:\n")
    for o in outs:
        t, tg, r = tables[o["scenario"]][o["ref"]], o["targets"], o["r"]
        chk = [
            ("CTR", t["ctr"], r["click_rate"], 0.05),
            ("nộp/nhấp", t["apply_per_click"], tg["click_to_apply"], 0.05),
            ("hồ sơ/tuần người chủ động", t["applies_per_week_active"], tg["weekly_applications_active"], 0.10),
        ]
        txt = "; ".join(
            f"{n} {v:.3f} (đích {g}, lệch {v / g - 1:+.0%}{'' if abs(v / g - 1) <= tol else ' **vượt ngưỡng**'})"
            for n, v, g, tol in chk
        )
        L.append(f"- {o['scenario']}: {txt}.")
    L.append("")
    for o in outs:
        t = tables[o["scenario"]]
        hires = {k: t[k]["hires_per_100"] for k in t}
        ok_hi = max(hires, key=hires.get) == "oracle"
        ok_lo = min(hires, key=hires.get) == "random"
        L.append(
            f"- {o['scenario']}: oracle cao nhất: {'có' if ok_hi else '**không**'}; random thấp nhất: "
            f"{'có' if ok_lo else '**không**'}. Hằng số hiệu chỉnh c1..c4 = {', '.join(f'{x:.3g}' for x in o['c'])}."
        )
    for o in outs:
        sc, t = o["scenario"], tables[o["scenario"]]
        L += [
            "",
            f"## Kịch bản {sc} ({o['n_users']} người)",
            "",
            "| Hệ | nDCG@10 offline | Được nhận /100 người | Δ so với tham chiếu [CI95] | Phỏng vấn /100 | Nộp /người | Δ nộp/người [CI95] | Nộp/tuần (chủ động) | Có nộp ít nhất 1 | CTR | Nộp/nhấp | Độ hợp 10 tin đầu | Độ phủ kho | Hết danh sách |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name in order:
            v = t[name]
            d = v.get("d_hires_per_100")
            dtxt = "tham chiếu" if d is None else f"{d[0]:+.2f} [{d[1]:+.2f}; {d[2]:+.2f}]"
            da = v.get("d_applies_per_user")
            datxt = "tham chiếu" if da is None else f"{da[0]:+.3f} [{da[1]:+.3f}; {da[2]:+.3f}]"
            off = f"{offline[name]:.3f}" if name in offline else "–"
            L.append(
                f"| {name} | {off} | {v['hires_per_100']:.2f} | {dtxt} | {v['interviews_per_100']:.1f} | {v['applies_per_user']:.3f} | {datxt} "
                f"| {v['applies_per_week_active']:.2f} | {v['share_any_apply']:.0%} | {v['ctr']:.3f} | {v['apply_per_click']:.3f} "
                f"| {v['top10_fit']:.3f} | {v['coverage']:.1%} | {v['exhausted']:.0%} |"
            )
    L += ["", "## Tham số hành vi (ASSUMPTION, dùng mức mid)", "", "| Tham số | Giá trị |", "|---|---|"]
    for k, v in ip.items():
        L.append(f"| {k} | {json.dumps(v, ensure_ascii=False)} |")
    L += ["", "## Hạn chế", ""] + [
        "- Độ hợp dùng trùng kỹ năng và tên công việc, cùng loại tín hiệu mà TF-IDF và BM25 dùng, nên mô phỏng có xu hướng ưu ái hệ dựa trên văn bản.",
        "- Hằng số được hiệu chỉnh trên hệ tham chiếu; số tuyệt đối của các hệ khác phụ thuộc vào giả định, chỉ nên đọc chênh lệch và thứ tự.",
        "- Điều không chấp nhận (viết tự do) và ưu tiên làm từ xa chưa được dùng; khoảng cách đi làm chỉ xét cùng tỉnh hay khác tỉnh.",
        "- Phỏng vấn và được nhận xảy ra ngay khi nộp; không có cạnh tranh giữa người tìm việc, tin không hết hạn.",
        "- Mọi kết quả ở đây là mô phỏng: cho biết code chạy và các hệ khác nhau thế nào dưới giả định, không cho biết người thật hành xử ra sao.",
    ]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=str(ROOT / "data" / "sim" / "run1"))
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS), choices=SCENARIOS)
    ap.add_argument("--out-name", default="interact_geo", help="thư mục kết quả trong --run")
    ap.add_argument("--set", action="append", default=[], help="đổi một giả định, ví dụ relevance_gamma=1")
    args = ap.parse_args()
    args.cmd = (
        f"uv run python -u -m sim.interact --run {Path(args.run).as_posix()} --scenarios {' '.join(args.scenarios)} "
        f"--out-name {args.out_name}" + "".join(f" --set {x}" for x in args.set)
    )
    p = load_params()
    t0 = time.time()
    pool = Pool()
    systems, chosen = build_systems(pool, int(p["interaction"]["list_len"]["value"]))
    print(f"kho {pool.n} tin {POOL_YEAR}, dựng bộ gợi ý {time.time() - t0:.0f}s; tham số dev: {chosen}", flush=True)
    outs = [run_scenario(sc, Path(args.run), pool, systems, p, args.set) for sc in args.scenarios]
    tables = {o["scenario"]: summarize(o) for o in outs}
    out_dir = Path(args.run) / args.out_name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(
        json.dumps(
            {
                "chosen": chosen,
                "sets": args.set,
                "tables": tables,
                "calibration": {o["scenario"]: o["c"] for o in outs},
                "pages_per_session": {o["scenario"]: o["pages"] for o in outs},
                "weekly_applies_active_expected": {o["scenario"]: o["weekly_active"] for o in outs},
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    write_report(out_dir / "report.md", outs, tables, p, args)
    print(f"→ {out_dir / 'report.md'}")


if __name__ == "__main__":
    main()
