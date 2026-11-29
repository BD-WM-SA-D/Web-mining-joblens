"""Gợi ý việc làm theo nguyện vọng: xếp lại kết quả theo kỹ năng bằng nhóm đãi ngộ người dùng mong muốn.

Điểm của tin = điểm kỹ năng chuẩn hóa về 0–1 (chia cho điểm cao nhất của hồ sơ đó) + `weight` × tỉ lệ nguyện
vọng mà tin có. Chỉ tin có điểm kỹ năng > 0 mới được cộng, để tin không hợp kỹ năng không lọt vào chỉ nhờ đãi
ngộ. Với `weight` 0,3, một tin đạt 75% điểm kỹ năng của tin đứng đầu mà có đủ nguyện vọng sẽ vượt tin đứng đầu
không có nguyện vọng nào.

Nhóm đãi ngộ của tin lấy từ đầu ra của `batch.benefit_extractor` (luật từ khóa trên mục quyền lợi). Mỗi nhóm
khớp đi kèm một câu trong tin làm lý do, để người dùng thấy vì sao tin được đưa lên.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

WEIGHT = 0.3

# Nhóm có ở hơn 70% số tin (lương, thưởng, bảo hiểm, nghỉ phép, môi trường) gần như không phân biệt được tin,
# nên không đưa vào danh sách nguyện vọng để chọn.
WISHES = {
    "can_bang_cuoc_song": "làm hybrid/remote, giờ linh hoạt hoặc không OT",
    "thiet_bi": "được cấp laptop, thiết bị làm việc",
    "thang_tien": "có lộ trình thăng tiến rõ ràng",
    "phu_cap": "có phụ cấp (ăn trưa, đi lại, điện thoại...)",
    "dao_tao": "được đào tạo, hỗ trợ khóa học hoặc chứng chỉ",
}


def load_benefits(paths: list[Path]) -> dict[str, dict[str, list[str]]]:
    """job_uid → {nhóm đãi ngộ → các câu làm bằng chứng, theo thứ tự trong tin}."""
    import pandas as pd

    out: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for p in paths:
        df = pd.read_parquet(p).sort_values(["job_uid", "field", "sentence_index"])
        for r in df.itertuples():
            out[r.job_uid][r.benefit_group].append(r.sentence_text)
    return {j: dict(g) for j, g in out.items()}


def rerank(
    skill_scores: dict[str, float],
    wishes: list[str],
    benefits: dict[str, dict[str, list[str]]],
    weight: float = WEIGHT,
) -> dict[str, float]:
    top = max(skill_scores.values(), default=0.0)
    if top <= 0:
        return dict(skill_scores)
    out = {}
    for j, s in skill_scores.items():
        base = s / top
        if s > 0 and wishes:
            have = benefits.get(j, {})
            base += weight * sum(w in have for w in wishes) / len(wishes)
        out[j] = base
    return out


def explain(job_uid: str, wishes: list[str], benefits: dict[str, dict[str, list[str]]]) -> list[dict]:
    """Mỗi nguyện vọng tin có → câu đầu tiên trong tin nói về nhóm đó."""
    have = benefits.get(job_uid, {})
    return [{"benefit_group": w, "evidence": have[w][0]} for w in wishes if have.get(w)]
