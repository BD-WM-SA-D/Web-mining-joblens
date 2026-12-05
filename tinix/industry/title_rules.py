"""Luật xếp ngành theo TÊN CÔNG VIỆC (bỏ dấu, chữ thường). Chức năng trước, lĩnh vực sau; luật trước thắng."""

import re
import unicodedata

G = dict(
    KD="kinh_doanh_bán_hàng_chăm_sóc_khách_hàng",
    SX="sản_xuất_lao_động_phổ_thông_cơ_khí",
    MKT="marketing_truyền_thông_quảng_cáo_nội_dung",
    TC="tài_chính_kế_toán_ngân_hàng_bảo_hiểm",
    DL="du_lịch_nhà_hàng_khách_sạn_dịch_vụ",
    TK="thiết_kế_nghệ_thuật_giải_trí_truyền_hình_báo_chí",
    NS="nhân_sự_hành_chính_pháp_chế_tư_vấn",
    XD="xây_dựng_kiến_trúc_bất_động_sản",
    IT="công_nghệ_thông_tin_kỹ_thuật_số",
    LG="logistics_vận_tải_chuỗi_cung_ứng",
    DT="kỹ_thuật_điện_điện_tử_viễn_thông",
    GD="giáo_dục_đào_tạo_nghiên_cứu",
    YT="y_tế_dược_chăm_sóc_sức_khỏe_công_nghệ_sinh_học",
    NN="ngôn_ngữ_dịch_thuật",
    NONG="nông_nghiệp_năng_lượng_môi_trường",
)

RULES = [
    # --- từ rất đặc trưng, phải thắng trước
    ("SX", r"\bcnc\b|may phay|may tien|may cham|cat laser"),
    ("KD", r"cuoc goi|call ?center|thuong mai dien tu|\btmdt\b|shopee|lazada|tiktok|livestream|e-?commerce"),
    ("DT", r"\batm\b|bo mach|\bmotor\b|dong co dien|an ninh giam sat|camera|giai phap an ninh"),
    ("LG", r"hang hai|\bcang\b|tau bien"),
    (
        "DL",
        r"guest relation|phu bep|\bbep\b|dau bep|chef|phuc vu|pha che|barista|bartender|nha hang|khach san|restaurant|"
        r"suat an|bep an|can tin|cap duong|phuc long|highlands|starbucks|ca phe|cafe",
    ),
    # --- chức năng văn phòng
    (
        "TC",
        r"ke toan|kiem toan|tai chinh|financial|tin dung|ngan hang|bao hiem|kiem soat noi bo|rui ro|tuan thu|"
        r"compliance|thu quy|chung khoan",
    ),
    ("NN", r"phien dich|bien dich|translator|interpreter|nhan vien tieng (trung|anh|nhat|han)"),
    (
        "MKT",
        r"marketing|nghien cuu thi truong|content|\bseo\b|brand|thuong hieu|\bmedia\b|video|quay dung|"
        r"facebook|\bads\b|truc page|fanpage|website|activation",
    ),
    (
        "KD",
        r"kinh doanh|ban hang|\bsales?\b|sale admin|telesale|tu van (ban hang|khach hang|vien)|"
        r"cham soc khach hang|\bcskh\b|dich vu khach hang|customer service|cua hang|sieu thi|showroom|"
        r"\basm\b|\brsm\b|account (executive|manager)|phat trien thi truong|thi truong|dai dien thuong mai|"
        r"quan ly (khu vuc|vung|chi nhanh|nganh hang)|\bpg\b|trung bay|merchandise planning|store manager|"
        r"business development|tu van thoi trang",
    ),
    ("MKT", r"(?<!kenh )truyen thong|quang cao|\bpr\b"),
    (
        "NS",
        r"nhan su|tuyen dung|hanh chinh|thu ky|tro ly|\bhr\b|phap che|phap ly|luat|van phong|nhap lieu|\badmin\b|"
        r"c&b|tien luong|van thu|le tan",
    ),
    (
        "IT",
        r"\bit\b|cong nghe thong tin|\bcntt\b|phan mem|software|developer|lap trinh|tester|devops|du lieu|"
        r"\bdata\b|business analyst|may tinh|phan cung|helpdesk|\berp\b|he thong mang|network|cloud|database|"
        r"system administrator",
    ),
    (
        "LG",
        r"\bkho\b|thu kho|logistics?|giao hang|giao nhan|lai xe|tai xe|xuat nhap khau|mua hang|purchas|thu mua|"
        r"chuoi cung ung|supply chain|van tai|dieu phoi (xe|hang|doi xe)|dieu hanh xe|forwarder|chung tu|"
        r"xe nang|cung ung|\bvat tu\b|warehouse|nhap khau|hai quan|\bimport\b|\bexport\b",
    ),
    ("DL", r"thu ngan|tap vu|bao ve|an ninh|buong phong|du lich|\btour\b|\bbanh\b|ve sinh|giup viec"),
    # --- y tế, nông nghiệp – môi trường
    (
        "YT",
        r"\bduoc\b|duoc si|y te|bac si|dieu duong|thiet bi y te|my pham|vi sinh|sinh hoc|xet nghiem|phong mo|"
        r"khuc xa|nha khoa|dinh duong|\bspa\b|tham my",
    ),
    (
        "NONG",
        r"moi truong|xu ly nuoc|nuoc thai|nong nghiep|thuy san|chan nuoi|trong trot|thu y|nang luong|solar|"
        r"cay xanh|canh quan|lam nghiep|quan trac|trang trai",
    ),
    # --- xây dựng
    (
        "XD",
        r"xay dung|ket cau|kien truc|\bm&e\b|\bmep\b|\bme\b|toa nha|cong trinh|thi cong|du toan|noi that|civil|"
        r"cap thoat nuoc|pccc|phong chay|nhom kinh|cau duong|giao thong|thuy loi|trac d[ia]|\bqs\b|"
        r"shop ?drawing|hien truong|dau thau|\bthau\b|quyet toan|chi huy truong|ha tang|bat dong san|hoa vien|"
        r"ban ve|tho moc|\bmoc\b",
    ),
    ("KD", r"tu van|cong tac vien|dich vu"),
    # --- điện
    (
        "DT",
        r"dien tu|dien lanh|dieu hoa|(?<!nhan )vien thong|\bplc\b|tu dong hoa|tu dong|(?<!dai )\bdien\b|"
        r"electrical|electronic|automation|camera|nhiet lanh|tram bien ap|duong day",
    ),
    # --- thiết kế (sau xây dựng/điện để "thiết kế điện/kết cấu" đã được xếp)
    ("SX", r"thiet ke (co khi|khuon|ky thuat|may|che tao|san pham co)"),
    (
        "TK",
        r"thiet ke|designer|\bdesign\b|ve ky thuat|autocad|\b3d\b|stylist|(?<!lap )\brap\b|pattern|my thuat|"
        r"nhiep anh|quay phim|dung phim|animation|hoa si",
    ),
    # --- nghiên cứu, đào tạo
    ("SX", r"hoa nghiem|kiem nghiem"),
    ("GD", r"giao vien|giang vien|nghien cuu|\br&?d\b|phong thi nghiem|\blab\b|thi nghiem|thu nghiem|" r"dao tao"),
    # --- sản xuất, kỹ thuật chung (cuối cùng)
    (
        "SX",
        r"co khi|\bhan\b|tho han|\btien\b|phay|khuon|van hanh|cong nhan|san xuat|nha may|lap rap|bao tri|"
        r"bao duong|sua chua|\bqa\b|\bqc\b|kcs|chat luong|quality|\biso\b|may mac|\bmay\b|\bdet\b|giay|che bien|"
        r"ky su|ky thuat|engineer|technician|vat lieu|hoa chat|hoa hoc|ky su hoa|\bhse\b|\behs\b|an toan|"
        r"merchandis|don hang|ke hoach|quan doc|xuong|\bie\b|lo hoi|noi hoi|ep nhua|thang may|\bo to\b|lao dong|"
        r"to truong|truong ca|bao hanh|lap dat|kiem hang|kiem nghiem|kiem dinh|giam dinh|tham dinh|cong nghe|"
        r"thuc pham|in an|\bin\b|\bson\b|nhua|\bgo\b|production|maintenance|sinh quan|dong goi|so do|"
        r"dinh muc|kiem vai|phong mau|\bmau\b|thong ke|\bgsd\b|thuy luc|\bcad\b|thiet bi|quy trinh|"
        r"co so vat chat|cong bo san pham|phat trien san pham|technical|process",
    ),
]
RX = [(g, re.compile(p)) for g, p in RULES]


def fold(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.replace("đ", "d").replace("Đ", "D"))
    return " " + re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower()) + " "


def by_title(title: str) -> str | None:
    f = fold(title)
    for g, rx in RX:
        if rx.search(f):
            return g
    return None


GENERIC = re.compile(
    r"ky thuat|ky su|engineer|technician|cong nghe|thiet bi|technical|ky thuat vien|nhan vien|"
    r"chuyen vien|truong phong|pho phong|giam sat|quan ly|to truong|truong nhom|thuc tap sinh|"
    r"tuyen|can gap|lam viec tai|di lam ngay|luong|trieu|\d+|ha noi|ho chi minh|hcm"
)


def by_title_conf(title: str) -> tuple[str | None, str]:
    """(ngành, 'rõ'|'mờ'). 'mờ' = chỉ khớp nhờ từ chung chung như 'kỹ thuật', 'kỹ sư'."""
    g = by_title(title)
    if g is None:
        return None, ""
    rest = GENERIC.sub(" ", fold(title))
    return g, ("rõ" if by_title(rest) == g else "mờ")
