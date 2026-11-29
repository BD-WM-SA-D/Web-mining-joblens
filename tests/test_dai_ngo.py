"""Test cho phần nhận diện nhóm đãi ngộ: luật từ khóa, gộp nhóm, chia dev/test, κ, chấm điểm.

Câu trong test là câu tự soạn, không lấy từ dữ liệu crawl hay tập nhãn.
"""

import math

import pytest

from annotation.kappa_dai_ngo import kappa
from annotation.remap_dai_ngo import MERGE, build, labels_of, merge
from annotation.sample_dai_ngo_batch import is_fragment
from annotation.split_dai_ngo import fingerprint, side_of
from ie.dai_ngo_phobert import bootstrap_delta
from ie.dai_ngo_rules import GROUPS, predict
from ie.eval_dai_ngo import macro, prf, score

# ---------- luật từ khóa ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Thưởng tháng 13 và thưởng KPI theo quý", {"thuong"}),
        ("Lương tháng 13 đầy đủ", {"thuong"}),  # lương tháng 13 là thưởng, không phải lương
        ("13th month salary guaranteed", {"thuong"}),
        ("Lương tháng 13, review lương 2 lần mỗi năm", {"thuong", "luong"}),
        ("Mức lương thỏa thuận theo năng lực", {"luong"}),
        ("Đóng BHXH, BHYT đầy đủ theo luật", {"bao_hiem"}),
        ("Khám sức khỏe định kỳ hằng năm", {"bao_hiem"}),
        ("Được cấp MacBook Pro khi vào làm", {"thiet_bi"}),
        ("Làm việc hybrid 2 ngày mỗi tuần", {"can_bang_cuoc_song"}),
        ("Phụ cấp ăn trưa hằng tháng", {"phu_cap"}),
        ("Tham gia các khóa đào tạo nội bộ", {"dao_tao"}),
        # lỗi đã biết của luật: "hỗ trợ chi phí" bị tính thêm là phụ cấp (nhãn đúng chỉ là dao_tao)
        ("Hỗ trợ chi phí thi chứng chỉ AWS", {"dao_tao", "phu_cap"}),
        ("Lộ trình thăng tiến rõ ràng", {"thang_tien"}),
        ("Viết API cho hệ thống thanh toán", set()),
    ],
)
def test_rules_predict(text, expected):
    assert predict(text) == expected


def test_rules_cover_every_group():
    assert set(GROUPS) == {
        "luong",
        "thuong",
        "bao_hiem",
        "nghi_phep_team",
        "dao_tao",
        "phu_cap",
        "thiet_bi",
        "can_bang_cuoc_song",
        "thang_tien",
        "moi_truong_van_hoa",
        "phuc_loi_khac",
    }


# ---------- gộp nhóm ----------


def test_merge_maps_and_dedupes():
    assert merge(["review_luong", "luong", "bao_hiem_suc_khoe"]) == ["luong", "bao_hiem"]
    assert merge(["lam_tu_xa", "khong_ot"]) == ["can_bang_cuoc_song"]
    assert merge(["khong_co"]) == ["khong_co"]


def test_merge_targets_are_current_groups():
    assert set(MERGE.values()) <= set(GROUPS)


def _task(tid, choices, flag=None, cancelled=False, text="câu mẫu"):
    result = [{"from_name": "dai_ngo", "value": {"choices": choices}}]
    if flag:
        result.append({"from_name": "flag", "value": {"choices": [flag]}})
    return {
        "data": {"id": tid, "text": text, "nguon": "topcv", "section": "ben"},
        "annotations": [{"was_cancelled": cancelled, "result": result}],
    }


def test_labels_of_skips_cancelled():
    assert labels_of(_task("a-ben00", ["thuong"], flag="kho")) == (["thuong"], "kho")
    assert labels_of(_task("a-ben00", ["thuong"], cancelled=True)) == ([], None)


def test_build_applies_overrides_before_merge_and_drops():
    export = [_task("j1-ben00", ["phu_cap"]), _task("j1-ben01", ["khong_co"]), _task("j2-ben00", ["lam_tu_xa"])]
    manifest = {"sampled_for": {"j1-ben00": "ngau_nhien", "j1-ben01": "ngau_nhien", "j2-ben00": "lam_tu_xa"}}
    overrides = {
        "j1-ben00": {"labels": ["review_luong"], "why": "lương thử việc"},
        "j1-ben01": {"drop": True, "why": "tiêu đề"},
    }
    rows = build(export, manifest, overrides)
    assert [r["id"] for r in rows] == ["j1-ben00", "j2-ben00"]
    assert rows[0]["labels"] == ["luong"] and rows[0]["labels_raw"] == ["review_luong"] and rows[0]["edited"]
    assert rows[1]["labels"] == ["can_bang_cuoc_song"] and rows[1]["sampling"] == "lam_tu_xa"
    assert not rows[1]["edited"]


# ---------- chia dev/test ----------


def test_side_of_is_deterministic():
    sides = [side_of(f"topcv-{i}") for i in range(200)]
    assert sides == [side_of(f"topcv-{i}") for i in range(200)]
    assert 40 < sides.count("test") < 120  # khoảng 40%


def test_fingerprint_detects_label_change_not_order():
    rows = [{"id": "b", "labels": ["luong", "thuong"]}, {"id": "a", "labels": ["khong_co"]}]
    same = [{"id": "a", "labels": ["khong_co"]}, {"id": "b", "labels": ["thuong", "luong"]}]
    changed = [{"id": "a", "labels": ["khong_co"]}, {"id": "b", "labels": ["luong"]}]
    assert fingerprint(rows) == fingerprint(same)
    assert fingerprint(rows) != fingerprint(changed)


# ---------- κ ----------


def test_kappa():
    assert kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert math.isnan(kappa([False, False], [False, False]))
    # po = 0,75; pa = pb = 0,5 → pe = 0,5 → κ = 0,5
    assert kappa([True, True, False, False], [True, False, False, False]) == pytest.approx(0.5)


# ---------- chấm điểm ----------


def test_prf():
    assert prf(2, 1, 1) == pytest.approx((2 / 3, 2 / 3, 2 / 3))
    assert prf(0, 0, 0) == (0.0, 0.0, 0.0)


def test_score_and_macro():
    rows = [
        {"text": "x", "labels": ["luong"]},
        {"text": "y", "labels": ["thuong"]},
        {"text": "z", "labels": ["khong_co"]},
    ]
    preds = [{"luong"}, set(), set()]
    s = score(rows, preds)
    assert s["luong"] == pytest.approx((1.0, 1.0, 1.0, 1))
    assert s["thuong"][2] == 0.0
    assert macro(s) == pytest.approx(0.5)  # chỉ tính nhóm có câu dương


def test_bootstrap_delta_zero_for_same_predictions():
    rows = [{"text": "x", "labels": ["luong"]}, {"text": "y", "labels": ["khong_co"]}] * 5
    preds = [{"luong"}, set()] * 5
    assert bootstrap_delta(rows, preds, preds, reps=50) == (0.0, 0.0)


# ---------- job batch ----------


def test_benefit_extractor_rows_follow_contract():
    from batch.benefit_extractor import extract

    job = {
        "job_uid": "u1",
        "benefits": "Quyền lợi của bạn:\n- Thưởng tháng 13 và bảo hiểm sức khỏe\n- Liên hệ hr@congty.vn hoặc 0912345678 để hỏi lương",
        "description": "Viết API cho hệ thống thanh toán\nLàm việc hybrid 2 ngày mỗi tuần",
    }
    assert {r["field"] for r in extract([job], stub=False, run_id="r1")} == {"benefits"}  # mặc định
    rows = extract([job], stub=False, run_id="r1", fields=("benefits", "description"))
    got = {(r["field"], r["sentence_index"], r["benefit_group"]) for r in rows}
    assert got == {
        ("benefits", 1, "bao_hiem"),
        ("benefits", 1, "thuong"),
        ("benefits", 2, "luong"),
        ("description", 1, "can_bang_cuoc_song"),
    }  # tiêu đề "Quyền lợi:" bị bỏ nhưng vẫn giữ chỗ trong chỉ số câu
    cols = {"job_uid", "benefit_group", "field", "sentence_index", "sentence_text", "confidence"}
    assert all(cols | {"extractor_version", "run_id"} == set(r) for r in rows)
    pii = next(r["sentence_text"] for r in rows if r["benefit_group"] == "luong")
    assert "hr@congty.vn" not in pii and "0912345678" not in pii
    keys = [(r["job_uid"], r["field"], r["sentence_index"], r["benefit_group"]) for r in rows]
    assert len(keys) == len(set(keys))  # khóa chính không trùng


def test_benefit_extractor_skips_description_copy_of_benefits():
    from batch.benefit_extractor import extract

    job = {"job_uid": "u3", "benefits": "Thưởng tháng 13 hằng năm", "description": "Thưởng tháng 13 hằng năm"}
    rows = extract([job], stub=False, run_id="r", fields=("benefits", "description"))
    assert [r["field"] for r in rows] == ["benefits"]


def test_parse_fields_rejects_unknown():
    from batch.benefit_extractor import parse_fields

    assert parse_fields("benefits, description") == ("benefits", "description")
    with pytest.raises(SystemExit):
        parse_fields("requirements")


def test_benefit_extractor_handles_missing_fields():
    from batch.benefit_extractor import extract

    assert extract([{"job_uid": "u2", "benefits": None}], stub=True, run_id="r") == []


# ---------- rút mẫu ----------


@pytest.mark.parametrize(
    ("sent", "frag"),
    [
        ("Quyền lợi:", True),
        ("Chiều 13h00 – 17h00", True),
        ("Your Skills And Experience", True),
        ("Thưởng tháng 13 và du lịch hằng năm.", False),
    ],
)
def test_is_fragment(sent, frag):
    assert is_fragment(sent) is frag
