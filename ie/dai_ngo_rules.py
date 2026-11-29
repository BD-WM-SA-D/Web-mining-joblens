"""Baseline từ khóa cho nhận diện nhóm đãi ngộ ở cấp câu (đa nhãn).

Mỗi nhóm có một biểu thức chính quy; câu thuộc nhóm nào thì khớp biểu thức nhóm đó. Câu không khớp nhóm
nào được xem là không có đãi ngộ. Luật viết theo guideline và chỉnh dựa trên tập dev, không nhìn tập test.
"""

from __future__ import annotations

import re

# Cụm "lương tháng 13" thuộc nhóm thưởng, không tính là nói về lương.
_THIRTEENTH = re.compile(
    r"lương\s+tháng\s+(thứ\s+)?13\+*|lương\s+thứ\s+13|tháng\s+lương\s+thứ\s+13|13(th)?[\s-]*month(ly)?\s+(salary|pay)",
    re.IGNORECASE,
)

RULES: dict[str, str] = {
    "luong": r"lương|salary|thu nhập|income|compensation|\blcb\b|\bgross\b|\bupto\b|\bup to\b.*(vnd|usd|\$|triệu|tr\b|m\b)",
    "thuong": (
        r"thưởng|bonus|tháng\s+(lương\s+)?(thứ\s+)?13|lương\s+thứ\s+13|13(th)?[\s-]*month|\bgifts?\b|quà\s+(tặng|sinh nhật|tết)"
    ),
    "bao_hiem": r"bảo hiểm|insurance|\bbh(xh|yt|tn)\b|\bpvi\b|khám sức khỏe|health\s*check|health\s*care|healthcare|health plan",
    "nghi_phep_team": (
        r"nghỉ phép|ngày phép|annual leave|paid leave|vacation|ngày nghỉ lễ|các ngày lễ|public holidays?|nghỉ mát|du lịch|team\s*-?\s*building"
        r"|company trip|summer trip|\boutings?\b|picnic|party|tiệc|happy hour|sinh nhật|birthday|teambonding|team bonding|family day|\bleaves?\b"
    ),
    "dao_tao": (
        r"đào tạo|training|khóa học|\bcourses?\b|chứng chỉ|certification|certificate|mentor|cố vấn|learning|học tập|seminar|hội thảo"
        r"|coaching|udemy|coursera"
    ),
    "phu_cap": (
        r"phụ cấp|trợ cấp|allowance|stipend|ăn trưa|tiền ăn|gửi xe|xăng xe|công tác phí|hỗ trợ (chi phí|mua|đi lại|di chuyển|điện thoại)"
        r"|tăng ca|\bot\b.*(chi trả|lương|tính)|đài thọ|phúc lợi tiền mặt"
    ),
    "thiet_bi": r"thiết bị|laptop|macbook|máy tính|trang bị|equipment|màn hình|\blcd\b|workstation|phương tiện làm việc|công cụ",
    "can_bang_cuoc_song": (
        r"remote|hybrid|work from home|\bwfh\b|làm việc (từ xa|tại nhà)|(giờ|thời gian)( làm( việc)?)? linh hoạt"
        r"|flexible (working )?(hours?|time)|work.?life|không (phải )?ot|\bno ot\b|nghỉ (thứ )?(7|bảy)|nghỉ t7|chủ nhật"
        r"|weekends?|40.?hours?|check.?in linh hoạt|tự (chủ động )?(sắp xếp|quản lý) thời gian"
    ),
    "thang_tien": (
        r"thăng tiến|thăng chức|lộ trình|career (development )?path|career roadmap|promot|lên (các )?vị trí|nâng cấp bậc"
        r"|roadmap|fast.?track"
    ),
    "moi_truong_van_hoa": (
        r"môi trường|văn hóa|văn hoá|culture|environment|năng động|thân thiện|friendly|dynamic|cởi mở|trẻ trung|\byoung\b|flat hierarchy"
    ),
    "phuc_loi_khac": (
        r"pantry|snacks?|đồ ăn|\btrà\b|cà phê|cafe|coffee|\bdrinks?\b|fruit|hoa quả|bánh kẹo|văn phòng|\boffice\b|ưu đãi|\bloans?\b|vay\b"
    ),
}
COMPILED = {g: re.compile(p, re.IGNORECASE) for g, p in RULES.items()}
GROUPS = list(RULES)


def predict(text: str) -> set[str]:
    """Các nhóm đãi ngộ mà câu khớp. Rỗng nghĩa là không có đãi ngộ."""
    out = {g for g, rx in COMPILED.items() if g != "luong" and rx.search(text)}
    if COMPILED["luong"].search(_THIRTEENTH.sub(" ", text)):
        out.add("luong")
    return out
