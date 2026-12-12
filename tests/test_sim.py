"""Test bộ sinh khung hồ sơ ảo trên bảng thị trường giả (không cần Tinix, không gọi LLM)."""

import numpy as np
import pytest

from sim.params import load_params, resolve
from sim.skeleton import assign_funnel, check_rules, gap_sd, sample_pool, skeleton_for_llm
from sim.validate import marginal_checks, near_duplicates

LEVELS = ["intern", "staff", "lead", "manager", "director"]


def fake_market() -> dict:
    salary = {"ind|level|band|region": {}, "ind|level|band": {}, "ind|level": {}, "level|band": {}, "level": {}}
    for lv, med in zip(LEVELS, [4.0, 12.0, 16.0, 22.0, 28.0], strict=True):
        salary["level"][lv] = {"median_mvnd": med, "n": 100}
    return {
        "industry_share": {"it": 0.4, "kd": 0.6},
        "industry_names": {"it": "Công nghệ thông tin", "kd": "Kinh doanh"},
        "level_given_industry": {i: {"intern": 0.1, "staff": 0.7, "lead": 0.1, "manager": 0.07, "director": 0.03} for i in ("it", "kd")},
        "edu_likelihood_ratio_given_level": {lv: dict.fromkeys(["thpt", "trung_cap", "cao_dang", "dai_hoc", "sau_dai_hoc"], 1.0) for lv in LEVELS},
        "exp_required_percentiles": {lv: {"10": 1.0, "25": 3.0, "50": 5.0} for lv in LEVELS},
        "province_share_urban": {"Hồ Chí Minh": 0.6, "Hà Nội": 0.4},
        "province_share_rural": {"Bình Dương": 1.0},
        "salary": salary,
    }  # fmt: skip


@pytest.fixture(scope="module")
def pool():
    r = resolve(load_params(), "mid")
    m = fake_market()
    recs, rej = sample_pool(r, m, 3000, 11, "t")
    return r, m, recs, rej


def test_rules_hold(pool):
    r, m, recs, _ = pool
    for x in recs:
        assert check_rules(x, r, m) == []
        assert x["years_experience"] <= x["age"] - 18
        assert 0.5 <= x["salary_expectation_vnd"] / x["market_median_vnd"] <= 2.0
        if x["job_level"] in ("lead", "manager", "director"):
            assert x["years_experience"] >= 3


def test_gap_calibration(pool):
    r, _, recs, _ = pool
    share = np.mean([x["expectation_gap"] > 0.25 for x in recs])
    assert abs(share - r["p_gap_over_25"]) < 0.03
    assert gap_sd(0.15, 0.35) == pytest.approx(0.2595, abs=1e-3)


def test_marginals_pass(pool):
    r, m, recs, _ = pool
    checks = marginal_checks(recs[:1000], r, m, load_params()["validation"])
    assert all(c["pass"] for c in checks), [c["check"] for c in checks if not c["pass"]]


def test_deterministic():
    r, m = resolve(load_params(), "low"), fake_market()
    a, _ = sample_pool(r, m, 20, 5, "x")
    b, _ = sample_pool(r, m, 20, 5, "x")
    assert a == b


def test_llm_view_hides_funnel(pool):
    _, _, recs, _ = pool
    sk = skeleton_for_llm(recs[0])
    assert "funnel" not in sk and "market_median_vnd" not in sk and "market_cell" not in sk


def test_funnel_mean_matches_scenario(pool):
    r, _, recs, _ = pool
    styles = ["selective", "stretch_seeker", "spray_and_pray"]
    rows = [dict(x, enrichment={"application_behavior": {"apply_style": styles[i % 3]}}) for i, x in enumerate(recs)]
    assign_funnel(rows, r)
    assert np.mean([x["funnel"]["p_view_apply"] for x in rows]) == pytest.approx(r["view_to_apply"], rel=1e-4)
    assert np.mean([x["funnel"]["p_impression_click"] for x in rows]) == pytest.approx(r["click_rate"], rel=1e-4)


def test_near_duplicates():
    e = {
        "skills": [{"name": "Excel", "level": 2}],
        "target_roles": ["Nhân viên kinh doanh"],
        "reason_for_salary_expectation": "nghe bạn bè nói",
    }
    recs = [
        {"enrichment": {**e, "short_bio": "Tôi làm bán hàng ba năm ở Bình Dương, muốn tìm việc gần nhà."}},
        {"enrichment": {**e, "short_bio": "Tôi làm bán hàng ba năm ở Bình Dương, muốn tìm việc gần nhà."}},
        {"enrichment": {**e, "short_bio": "Mình mới tốt nghiệp kế toán, chưa có kinh nghiệm, đang học thêm Excel."}},
    ]  # fmt: skip
    drop, disp, exact = near_duplicates(recs, 0.92)
    assert drop == [1] and exact == 1 and 0 < disp < 1


def test_interact_random_numbers_and_pages():
    from sim.interact import impressions, pos_bias, u01

    xs = [u01(0, uid, j, 0) for uid in range(50) for j in range(100)]
    assert all(0 <= x < 1 for x in xs) and abs(np.mean(xs) - 0.5) < 0.02
    assert u01(1, 2, 3, 0) == u01(1, 2, 3, 0) and u01(1, 2, 3, 0) != u01(1, 2, 3, 1)
    imps = impressions(np.arange(25), 3, 10)
    assert [j for j, _ in imps] == list(range(25)) and imps[10] == (10, 1)
    # nhiều trang mỗi phiên: thứ hạng tính lại từ 1 ở mỗi trang, hết danh sách thì dừng
    imps = impressions(np.arange(100), 2, 10, pages=3)
    assert len(imps) == 60 and imps[30] == (30, 1) and imps[29] == (29, 10)
    assert len(impressions(np.arange(25), 2, 10, pages=3)) == 25
    assert pos_bias(1) == 1.0 and pos_bias(3) < pos_bias(2)


def test_interact_calibration_counts_hire_stop():
    from sim.interact import _chain, calibrate, survival, weekly_applies_active

    rng = np.random.default_rng(0)
    X_list = [(uid, rng.uniform(0.2, 1.0, size=(200, 4))) for uid in range(30)] + [(30, np.zeros((0, 4)))]
    r = {"click_rate": 0.05, "apply_to_interview": 0.1, "interview_to_hire": 0.5}
    c = calibrate(X_list, r, 0.13)
    S = survival(X_list, c)
    X = np.vstack([x for _, x in X_list])
    assert len(S) == len(X) and S[0] == 1.0 and np.all(np.diff(S[:200]) <= 0)
    # sau khi gán trọng số sống sót, tỉ lệ các bước đúng bằng đích
    w = S.copy()
    for k, tg in enumerate((0.05, 0.13, 0.1, 0.5)):
        rate = np.average(np.minimum(1, c[k] * X[:, k]), weights=w)
        assert abs(rate / tg - 1) < 0.01
        w = w * np.minimum(1, c[k] * X[:, k])
    # bỏ qua luật dừng thì cần hằng số nhỏ hơn, và số hồ sơ kỳ vọng lớn hơn
    c0 = _chain(X, np.ones(len(X)), (0.05, 0.13, 0.1, 0.5))
    assert c0[0] < c[0]

    class U:
        active = True

    users = [U() for _ in range(31)]
    assert weekly_applies_active(X_list, users, c, 4, stop=False) > weekly_applies_active(X_list, users, c, 4)


def test_interact_overrides():
    from sim.interact import apply_overrides

    ip = {
        "relevance_gamma": 2.0,
        "industry_factor": {"same": 1.0, "other": 0.5},
        "level_factor": {"one_step": 0.5, "two_plus": 0.15},
    }
    r = {"click_rate": 0.05}
    apply_overrides(ip, r, ["relevance_gamma=1", "industry_factor.other=0.3", "level_scale=0.5", "click_rate=0.1"])
    assert ip["relevance_gamma"] == 1 and ip["industry_factor"] == {"same": 1.0, "other": 0.3}
    assert ip["level_factor"] == {"one_step": 0.25, "two_plus": 0.075} and r["click_rate"] == 0.1
    for bad in ("nope=1", "industry_factor.nope=1", "industry_factor=1"):
        try:
            apply_overrides(ip, r, [bad])
        except KeyError:
            continue
        raise AssertionError(bad)


def test_geo_pay_rerank():
    from tinix.reco import GeoPay

    gp = GeoPay([["Hà Nội"], ["Hồ Chí Minh"], None, ["Hồ Chí Minh", "Hà Nội"]], [False, True, False, False],
                np.array([20.0, 10.0, np.nan, 5.0]))  # fmt: skip
    assert gp.prov_ok("Hà Nội").tolist() == [True, True, True, True]
    assert gp.prov_ok("Đà Nẵng").tolist() == [False, True, True, False]  # remote và không ghi tỉnh thì không trái
    assert gp.prov_ok(None) is None and gp.pay_score(None) is None
    assert gp.pay_score(10.0).tolist() == [1.0, 1.0, 0.5, 0.5]
    assert gp.pay_ok(10.0).tolist() == [True, True, True, False]
    sc = gp.add(np.zeros(4), "Đà Nẵng", 10.0, 0.2, 0.1)
    assert np.allclose(sc, [0.1, 0.3, 0.25, 0.05])
