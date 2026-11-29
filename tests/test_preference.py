"""Test gợi ý theo nguyện vọng (xếp lại theo nhóm đãi ngộ) và bộ chấm tay đi kèm."""

import pandas as pd
import pytest

from recsys.judge_kit import read_sheet, write_sheet
from recsys.judge_pref import kappa_pairs, kappa_sample, paired_ci, read_pref_profiles, wish_coverage
from recsys.preference import WISHES, explain, load_benefits, rerank

BEN = {
    "j1": {"can_bang_cuoc_song": ["Làm việc hybrid 2 ngày mỗi tuần"], "luong": ["Lương thỏa thuận"]},
    "j2": {"thiet_bi": ["Được cấp MacBook"]},
}


def test_rerank_lifts_job_with_wish():
    skill = {"j1": 0.8, "j2": 1.0, "j3": 0.0}
    out = rerank(skill, ["can_bang_cuoc_song"], BEN)
    assert out["j2"] == pytest.approx(1.0)
    assert out["j1"] == pytest.approx(0.8 + 0.3)  # vượt j2
    assert out["j3"] == 0.0  # không hợp kỹ năng thì không được cộng


def test_rerank_counts_share_of_wishes():
    out = rerank({"j1": 1.0}, ["can_bang_cuoc_song", "thiet_bi"], BEN)
    assert out["j1"] == pytest.approx(1.0 + 0.3 * 0.5)


def test_rerank_without_wishes_or_scores():
    assert rerank({"j1": 0.5, "j2": 0.25}, [], BEN) == {"j1": 1.0, "j2": 0.5}
    assert rerank({"j1": 0.0}, ["thiet_bi"], BEN) == {"j1": 0.0}


def test_explain_gives_evidence_sentence():
    assert explain("j1", ["can_bang_cuoc_song", "thiet_bi"], BEN) == [
        {"benefit_group": "can_bang_cuoc_song", "evidence": "Làm việc hybrid 2 ngày mỗi tuần"}
    ]
    assert explain("j9", ["thiet_bi"], BEN) == []


def test_load_benefits_keeps_sentence_order(tmp_path):
    p = tmp_path / "b.parquet"
    pd.DataFrame(
        [
            {
                "job_uid": "j1",
                "benefit_group": "thuong",
                "field": "benefits",
                "sentence_index": 3,
                "sentence_text": "B",
            },
            {
                "job_uid": "j1",
                "benefit_group": "thuong",
                "field": "benefits",
                "sentence_index": 1,
                "sentence_text": "A",
            },
        ]
    ).to_parquet(p)
    assert load_benefits([p]) == {"j1": {"thuong": ["A", "B"]}}


def test_wish_coverage():
    assert wish_coverage(["j1", "j2"], ["can_bang_cuoc_song"], BEN) == 0.5
    assert wish_coverage(["j1"], ["can_bang_cuoc_song", "thiet_bi"], BEN) == 0.0


def test_paired_ci_constant_difference():
    mean, lo, hi = paired_ci([0.5, 0.7, 0.9], [0.4, 0.6, 0.8], reps=200)
    assert (mean, lo, hi) == pytest.approx((0.1, 0.1, 0.1))


def test_read_pref_profiles_rejects_unknown_wish(tmp_path):
    p = tmp_path / "p.csv"
    p.write_text("profile_id,skills,wishes\np01a,Python;SQL,thiet_bi\n", encoding="utf-8")
    assert read_pref_profiles(p) == [{"profile_id": "p01a", "skills": ["Python", "SQL"], "wishes": ["thiet_bi"]}]
    p.write_text("profile_id,skills,wishes\np01a,Python,luong\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_pref_profiles(p)


def test_kappa_sample_hides_grades_and_is_deterministic():
    rows = [{"profile_id": f"p{i}", "job_uid": "j", "grade": "2"} for i in range(20)]
    s = kappa_sample(rows, 5)
    assert len(s) == 5 and all(r["grade"] == "" for r in s)
    assert s == kappa_sample(rows, 5)
    assert rows[0]["grade"] == "2"  # phiếu người 1 không bị sửa


def test_kappa_pairs_match_by_profile_and_job():
    first = [{"profile_id": "p1", "job_uid": "a", "grade": "2"}, {"profile_id": "p2", "job_uid": "a", "grade": "0"}]
    second = [
        {"profile_id": "p2", "job_uid": "a", "grade": "1"},
        {"profile_id": "p1", "job_uid": "a", "grade": "2"},
        {"profile_id": "p3", "job_uid": "a", "grade": "1"},  # người 1 không có
        {"profile_id": "p1", "job_uid": "b", "grade": ""},  # chưa chấm
    ]
    assert kappa_pairs(first, second) == [(0, 1), (2, 2)]


def test_wishes_are_discriminative_groups_only():
    assert not set(WISHES) & {"luong", "thuong", "bao_hiem", "nghi_phep_team", "moi_truong_van_hoa"}


def test_sheet_with_guide_roundtrip(tmp_path):
    from openpyxl import load_workbook

    path = tmp_path / "s.xlsx"
    write_sheet([{"profile_id": "p1", "benefits": "- Thưởng", "grade": ""}], path, notes=["2 = rất hợp"])
    assert read_sheet(path) == [{"profile_id": "p1", "benefits": "- Thưởng", "grade": ""}]
    assert load_workbook(path)["huong_dan"]["A1"].value == "2 = rất hợp"
