"""Test các hàm thuần của pipeline Tinix (không cần dữ liệu trong data/)."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pytest

from service.skills import SkillCatalog
from tinix.common import newcombe, norm_title, unflatten, wilson
from tinix.reco import metrics
from tinix.skills import log_odds, norm_span


def test_unflatten_tach_gach_dau_dong_nhung_giu_khoang_so():
    assert unflatten("Yêu cầu: - Biết Excel - Có bằng lái") == "Yêu cầu:\nBiết Excel\nCó bằng lái"
    assert unflatten("Lương 8 - 10 triệu") == "Lương 8 - 10 triệu"
    assert unflatten(None) == ""


def test_norm_title_bo_dia_diem_luong_ngoac():
    assert norm_title("Nhân Viên Kinh Doanh (Lương Cứng 10tr) - Tại Hà Nội") == "nhân viên kinh doanh"
    assert norm_title("Kế toán tổng hợp - Thu nhập 15 triệu") == "kế toán tổng hợp"
    assert norm_title("C# Developer") == "c# developer"
    assert norm_title(None) == ""


def test_wilson():
    lo, hi = wilson(50, 100)
    assert lo < 0.5 < hi and hi - lo == pytest.approx(0.19, abs=0.01)
    assert all(math.isnan(x) for x in wilson(0, 0))
    assert wilson(0, 10)[0] == 0.0


def test_newcombe_chua_0_khi_hai_ti_le_bang_nhau():
    d, lo, hi = newcombe(30, 100, 30, 100)
    assert d == 0 and lo < 0 < hi
    d, lo, hi = newcombe(10, 1000, 200, 1000)
    assert d == pytest.approx(0.19) and lo > 0


def test_log_odds_ky_nang_rieng_cua_nhom_duong():
    group, rest = Counter({"MISA": 30, "Excel": 50}), Counter({"MISA": 1, "Excel": 500})
    z = log_odds(group, rest, group + rest)
    assert z["MISA"] > 0 > z["Excel"]


def test_norm_span_ve_ten_chuan_hoac_chu_thuong():
    cat = SkillCatalog()
    assert norm_span("python", cat) == "Python"
    assert norm_span("Vận Hành Máy CNC,", cat) == "vận hành máy cnc"
    assert norm_span("1", cat) is None


def test_metrics_ndcg():
    m = metrics(np.array([5, 1, 2, 3, 4, 6, 7, 8, 9, 10]), {1})
    assert m["ndcg@10"] == pytest.approx(1 / math.log2(3))
    assert m["mrr"] == 0.5 and m["p@10"] == 0.1
