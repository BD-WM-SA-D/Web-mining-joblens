"""Test gợi ý theo nguyện vọng (xếp lại theo nhóm đãi ngộ)."""

import pytest

from service.preference import WISHES, explain, rerank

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


def test_wishes_are_discriminative_groups_only():
    assert not set(WISHES) & {"luong", "thuong", "bao_hiem", "nghi_phep_team", "moi_truong_van_hoa"}
