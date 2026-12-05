"""Gán ngành chuẩn (16 nhóm VietJobs) cho Tinix đã làm sạch. Ghi data/tinix/industry.parquet.

    uv run python -m tinix.industry.weak_labels

Ba nguồn, theo thứ tự:
1. Ngành chính Tinix rõ nghĩa → ánh xạ tay (MANUAL, mức "chắc").
2. Ngành chính mơ hồ / không phải ngành / trống → luật theo tên công việc (`tinix.industry.title_rules`).
3. Ngành chính nhỏ, chưa ánh xạ tay → luật từ khóa trên tên ngành.
Tất cả là NHÃN YẾU: chỉ dùng để train, không dùng làm tập test.
"""

from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from tinix.industry.title_rules import G, by_title_conf, fold

SRC = "data/tinix/clean.parquet"
OUT = "data/tinix/industry.parquet"

# ngành chính Tinix rõ nghĩa → nhóm chuẩn
MANUAL = {
    "Bán hàng - Kinh doanh": "KD",
    "Kế toán": "TC",
    "Chăm sóc khách hàng": "KD",
    "Giáo dục - Đào tạo": "GD",
    "Xây dựng": "XD",
    "Khách sạn - Nhà hàng - Du lịch": "DL",
    "Cơ khí - Ô tô - Tự động hóa": "SX",
    "Marketing": "MKT",
    "Lao động phổ thông": "SX",
    "Nhân sự": "NS",
    "Điện - Điện tử - Điện lạnh": "DT",
    "Dược phẩm": "YT",
    "Bất động sản": "XD",
    "Hành chính - Thư ký": "NS",
    "Tài chính - Đầu tư - Chứng Khoán": "TC",
    "Vận Tải - Lái xe - Giao nhận": "LG",
    "Xuất Nhập Khẩu": "LG",
    "Thu mua - Kho Vận - Chuỗi cung ứng": "LG",
    "Kiến trúc - Thiết kế nội ngoại thất": "XD",
    "IT Phần mềm": "IT",
    "Ngân hàng": "TC",
    "Thiết kế - Sáng tạo nghệ thuật": "TK",
    "Luật - Pháp Lý - Tuân thủ": "NS",
    "Bán sỉ - Bán lẻ - Quản lý cửa hàng": "KD",
    "IT phần mềm": "IT",
    "Nhân viên kinh doanh": "KD",
    "Marketing - PR": "MKT",
    "Tư vấn/ Chăm sóc khách hàng": "KD",
    "Sản xuất - Lắp ráp - Chế biến": "SX",
    "Kế toán - Kiểm toán": "TC",
    "Phát triển thị trường": "KD",
    "Thiết kế - Mỹ thuật": "TK",
    "Y tế - Chăm sóc sức khỏe": "YT",
    "Y tế - Dược": "YT",
    "Thư ký - Trợ lý": "NS",
    "Bán hàng": "KD",
    "IT Phần cứng - Mạng": "IT",
    "Thông tin - Truyền thông - Quảng cáo": "MKT",
    "Giao nhận/ Vận chuyển/ Kho bãi": "LG",
    "Thư ký": "NS",
    "Hành chính - Văn phòng": "NS",
    "Kiến trúc - Thiết kế nội thất": "XD",
    "Nông - Lâm - Ngư nghiệp": "NONG",
    "Tiếp thị - Quảng cáo": "MKT",
    "Vật tư/Thiết bị/Mua hàng": "LG",
    "Ngân hàng/ Tài Chính": "TC",
    "Sản xuất": "SX",
    "Nông nghiệp": "NONG",
    "Bảo hiểm": "TC",
    "Công nghiệp": "SX",
    "Thiết kế đồ họa - Web": "TK",
    "Quảng cáo": "MKT",
    "Chăm sóc sức khỏe": "YT",
    "Khách sạn - Nhà hàng": "DL",
    "Nghệ thuật": "TK",
    "Dược": "YT",
}
# ngành chính mơ hồ hoặc không phải ngành → xếp theo tên công việc
BY_TITLE = {
    "Khoa học - Kỹ thuật",
    "Vận hành - Bảo trì - Bảo dưỡng",
    "Thực phẩm - Đồ uống",
    "Dệt may - Da giày - Thời trang",
    "Quản lý tiêu chuẩn và chất lượng",
    "Quản lý dự án",
    "Kỹ thuật",
    "QA-QC/ Thẩm định/ Giám định",
    "Kỹ thuật ứng dụng",
    "Quan hệ đối ngoại",
    "An ninh - Bảo vệ",
    "Thực tập sinh",
    "Thực tập",
    "Việc làm cấp cao",
}
# phần đuôi: luật từ khóa trên tên ngành (luật trước thắng)
TAIL = [
    (g, re.compile(p))
    for g, p in [
        ("IT", r"cong nghe thong tin|\bit\b|software|developer|lap trinh|phan mem|data|helpdesk|devops|tester"),
        ("TC", r"ke toan|kiem toan|tai chinh|ngan hang|chung khoan|bao hiem|dau tu|thue"),
        ("MKT", r"marketing|\bpr\b|quang cao|truyen thong|content|noi dung|seo|digital"),
        ("TK", r"thiet ke do hoa|my thuat|nghe thuat|game|giai tri|bao chi|truyen hinh|quay phim|nhiep anh|thoi trang"),
        ("XD", r"xay dung|kien truc|bat dong san|noi that|dia oc"),
        ("LG", r"logistic|van tai|giao nhan|kho van|xuat nhap khau|chuoi cung ung|thu mua|lai xe|kho bai"),
        ("DT", r"dien tu|vien thong|dien lanh|\bdien\b"),
        ("YT", r"y te|duoc|benh vien|dieu duong|suc khoe|sinh hoc|nha khoa|tham my|spa"),
        ("GD", r"giao duc|dao tao|giao vien|giang day|nghien cuu"),
        ("NN", r"phien dich|bien dich|ngon ngu|tieng (anh|trung|nhat|han)"),
        ("NONG", r"nong|lam nghiep|ngu nghiep|thuy san|moi truong|nang luong"),
        ("NS", r"nhan su|hanh chinh|thu ky|tro ly|phap ly|phap che|luat|tuyen dung"),
        ("DL", r"nha hang|khach san|du lich|bep|phuc vu|\bf&b\b|dich vu(?! khach hang)"),
        ("SX", r"san xuat|co khi|lao dong pho thong|ky thuat|nha may|cong nghiep|o to|che bien|det may|bao tri|qc|qa"),
        ("KD", r"kinh doanh|ban hang|sale|cham soc khach hang|tu van|cua hang|ban le|telesale"),
    ]
]


def by_tail(industry: str) -> str | None:
    f = fold(industry)
    return next((g for g, rx in TAIL if rx.search(f)), None)


def assign(primary: str | None, title: str) -> tuple[str | None, str, str]:
    """→ (mã nhóm, nguồn, mức). nguồn: nganh_tay | ten_cv | nganh_tu_khoa | ''."""
    if primary in MANUAL:
        return MANUAL[primary], "nganh_tay", "rõ"
    if not isinstance(primary, str) or primary in BY_TITLE:
        g, conf = by_title_conf(title)
        return g, ("ten_cv" if g else ""), conf
    g = by_tail(primary)
    if g:
        return g, "nganh_tu_khoa", "rõ"
    g, conf = by_title_conf(title)  # tên ngành lạ → thử tên công việc
    return g, ("ten_cv" if g else ""), conf


def main() -> None:
    d = pd.read_parquet(SRC, columns=["id", "job_title", "industry_primary", "year"])
    res = [assign(p, t) for p, t in zip(d.industry_primary, d.job_title.fillna(""))]
    out = pd.DataFrame(
        {
            "id": d.id,
            "industry_code": [r[0] for r in res],
            "industry_std": [G[r[0]] if r[0] else None for r in res],
            "industry_src": [r[1] for r in res],
            "industry_conf": [r[2] for r in res],
        }
    )
    out.to_parquet(OUT, index=False)
    n = len(out)
    print(f"{n:,} tin → {OUT}")
    print("có ngành chuẩn:", f"{out.industry_code.notna().sum():,} ({out.industry_code.notna().mean() * 100:.1f}%)")
    for k, v in Counter(zip(out.industry_src, out.industry_conf)).most_common():
        print(f"  nguồn={k[0] or '(không)':14} mức={k[1] or '-':3} {v:>8,} ({v / n * 100:.1f}%)")
    print("\nPhân bố (chỉ mức 'rõ'):")
    vc = out[out.industry_conf == "rõ"].industry_code.value_counts()
    for k, v in vc.items():
        print(f"  {k:5} {v:>8,}  {G[k]}")


if __name__ == "__main__":
    main()
