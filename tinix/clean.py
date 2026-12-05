"""Làm sạch bộ Tinix Vietnam Job Descriptions (Hugging Face `tinixai/vietnamese-job-descriptions`, CC BY-NC 4.0).

    uv run python -m tinix.clean                      # đọc data/tinix/data.parquet
    uv run python -m tinix.clean --vietjobs data/vietjobs/VietJobs.csv

Ghi `data/tinix/clean.parquet` và `data/tinix/clean_report.json` (thống kê trước/sau). Không commit dữ liệu.
Trích dẫn khi dùng: Le et al., CareerPathKG, EACL 2026 Industry Track.

Các bước (theo thứ tự, đếm số dòng bị bỏ ở mỗi bước):
1. Chuẩn hóa văn bản: Unicode NFC, gộp khoảng trắng.
2. Bỏ trùng y hệt: cùng tiêu đề + công ty + mô tả (sau chuẩn hóa chữ thường).
3. Bỏ trùng mẫu: cùng mô tả + yêu cầu (mô tả ≥ 100 ký tự) – giữ bản năm mới nhất.
4. Bỏ tin quá ngắn: mô tả < 10 từ và yêu cầu < 5 từ (không đủ văn bản cho bài trích xuất).
5. Che PII (SĐT, email) trong mô tả / yêu cầu / quyền lợi bằng `common.text.mask_pii`.
6. Cột chuẩn: lương (triệu VND), tỉnh/thành nhận ra từ địa chỉ, danh sách ngành, học vấn, cấp bậc, hình thức.
   Cột kinh nghiệm gốc **không dùng được** (lệch có hệ thống so với văn bản, xem results) – giữ nguyên ở
   `experience_raw`, thêm `exp_years_text` trích từ văn bản.
7. Đánh dấu: `lang` (vi/en), `in_vietjobs` (200 ký tự đầu mô tả trùng một tin VietJobs).
"""

from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from common.text import mask_pii

ROOT = Path(__file__).resolve().parents[1]
TEXT = ("job_description", "requirements", "benefits")
VI_CHARS = re.compile(r"[ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.I)
PII = re.compile(r"<PHONE>|<EMAIL>")
NONE_IND = {"chưa xác định", "nghề nghiệp khác", "khác", ""}
# 63 tỉnh/thành trước sáp nhập 2025 (dữ liệu 2022–2026 dùng cả tên cũ) + bí danh hay gặp. Khớp trên chữ đã bỏ dấu.
PROVINCES = {
    "Hồ Chí Minh": ["ho chi minh", "hcm", "tphcm", "sai gon", "saigon"],
    "Hà Nội": ["ha noi", "hanoi"],
    "Đà Nẵng": ["da nang"],
    "Hải Phòng": ["hai phong"],
    "Cần Thơ": ["can tho"],
    "Bình Dương": ["binh duong"],
    "Đồng Nai": ["dong nai"],
    "Bắc Ninh": ["bac ninh"],
    "Hưng Yên": ["hung yen"],
    "Hải Dương": ["hai duong"],
    "Vĩnh Phúc": ["vinh phuc"],
    "Quảng Ninh": ["quang ninh"],
    "Long An": ["long an"],
    "Bà Rịa - Vũng Tàu": ["ba ria", "vung tau"],
    "Khánh Hòa": ["khanh hoa", "nha trang"],
    "Nghệ An": ["nghe an"],
    "Thanh Hóa": ["thanh hoa"],
    "Thái Nguyên": ["thai nguyen"],
    "Bắc Giang": ["bac giang"],
    "Hà Nam": ["ha nam"],
    "Nam Định": ["nam dinh"],
    "Thái Bình": ["thai binh"],
    "Ninh Bình": ["ninh binh"],
    "Lâm Đồng": ["lam dong", "da lat"],
    "Thừa Thiên Huế": ["thua thien hue", "tp hue", "thanh pho hue"],
    "Quảng Nam": ["quang nam"],
    "Quảng Ngãi": ["quang ngai"],
    "Bình Định": ["binh dinh", "quy nhon"],
    "Phú Yên": ["phu yen"],
    "Gia Lai": ["gia lai"],
    "Đắk Lắk": ["dak lak", "daklak", "buon ma thuot"],
    "Tây Ninh": ["tay ninh"],
    "Tiền Giang": ["tien giang"],
    "Bến Tre": ["ben tre"],
    "An Giang": ["an giang"],
    "Kiên Giang": ["kien giang", "phu quoc"],
    "Cà Mau": ["ca mau"],
    "Sóc Trăng": ["soc trang"],
    "Vĩnh Long": ["vinh long"],
    "Đồng Tháp": ["dong thap"],
    "Trà Vinh": ["tra vinh"],
    "Bạc Liêu": ["bac lieu"],
    "Hậu Giang": ["hau giang"],
    "Bình Phước": ["binh phuoc"],
    "Bình Thuận": ["binh thuan"],
    "Ninh Thuận": ["ninh thuan"],
    "Kon Tum": ["kon tum"],
    "Đắk Nông": ["dak nong"],
    "Quảng Bình": ["quang binh"],
    "Quảng Trị": ["quang tri"],
    "Hà Tĩnh": ["ha tinh"],
    "Lào Cai": ["lao cai"],
    "Yên Bái": ["yen bai"],
    "Sơn La": ["son la"],
    "Điện Biên": ["dien bien"],
    "Lai Châu": ["lai chau"],
    "Hà Giang": ["ha giang"],
    "Cao Bằng": ["cao bang"],
    "Bắc Kạn": ["bac kan", "bac can"],
    "Lạng Sơn": ["lang son"],
    "Tuyên Quang": ["tuyen quang"],
    "Phú Thọ": ["phu tho"],
    "Hòa Bình": ["hoa binh"],
}
PROV_RE = [(name, re.compile(r"\b(?:" + "|".join(map(re.escape, al)) + r")\b")) for name, al in PROVINCES.items()]
EDU = {
    "không": "không yêu cầu",
    "cử nhân": "đại học",
    "kỹ sư": "đại học",
    "trung học": "THPT",
    "chứng chỉ": "chứng chỉ",
    "bằng cấp liên quan": "khác",
    "khác": "khác",
}


def nfc(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).map(lambda t: re.sub(r"\s+", " ", unicodedata.normalize("NFC", t)).strip())


def low(s: pd.Series) -> pd.Series:
    return s.str.lower()


def fold(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower())


STREET = re.compile(r"\b(?:dien bien phu|hiep binh phuoc|phu tho hoa)\b")
BIG = {"Hồ Chí Minh", "Hà Nội"}


def provinces(loc: str) -> list[str]:
    """Tên tỉnh chỉ lấy ở phần cuối mỗi đoạn địa chỉ ("Duy Tiên, Hà Nam"), vì tên đường/phường hay trùng tên tỉnh
    (Điện Biên Phủ, Hiệp Bình Phước, Hòa Bình, Thái Bình…). Không thấy gì thì mới dò HCM/Hà Nội trên cả chuỗi."""
    found: list[str] = []
    for seg in re.split(r"[;|]", loc):
        parts = [p for p in re.split(r",| - ", seg) if p.strip()]
        if not parts:
            continue
        tail = f" {STREET.sub(' ', fold(parts[-1]))} "
        for name, rx in PROV_RE:
            if rx.search(tail) and name not in found:
                found.append(name)
    if not found:
        f = f" {STREET.sub(' ', fold(loc))} "
        found = [name for name, rx in PROV_RE if name in BIG and rx.search(f)]
    return found


def parse_salary(s: str) -> tuple[float | None, float | None, bool, str | None]:
    t = s.lower()
    neg = bool(re.search(r"th[ỏo]a thu[ậa]n|thương lượng|cạnh tranh|negotiable|competitive", t))
    cur = "USD" if re.search(r"usd|\$", t) else ("VND" if re.search(r"vnd|đ|triệu|tr\b", t) else None)
    nums = []
    for m in re.finditer(r"\d+(?:[.,]\d+)*", t):
        raw = m.group()
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):  # 10.000.000 → 10000000
            v = float(re.sub(r"[.,]", "", raw))
        else:
            v = float(raw.replace(",", "."))
        nums.append(v)
    if not nums:
        return None, None, neg, cur
    unit = 1e6 if any(v >= 1e5 for v in nums) else 1.0  # số đồng → triệu; còn lại coi là triệu
    vals = [v / unit if unit > 1 else v for v in nums]
    if cur == "USD":
        vals = [v * 0.025 for v in nums]  # quy đổi thô 1 USD ≈ 25.000 VND, chỉ để lọc khoảng
    lo, hi = min(vals[:2]), max(vals[:2])
    if lo <= 0 or hi > 500:  # "0 vnd", số vô lý
        return None, None, neg, cur
    return lo, hi, neg, cur


def stats(df: pd.DataFrame, name: str, clean: bool) -> dict:
    n = len(df)
    desc_w = df.job_description.str.split().str.len()
    req_w = df.requirements.str.split().str.len()
    ben_w = df.benefits.str.split().str.len()
    allt = df.job_description + " " + df.requirements + " " + df.benefits
    key_full = low(df.job_title) + "|" + low(df.company_name) + "|" + low(df.job_description)
    key_tpl = low(df.job_description) + "|" + low(df.requirements)
    st = {
        "tên": name,
        "số tin": n,
        "theo năm": {int(k): int(v) for k, v in df.year.value_counts().sort_index().items()},
        "trùng y hệt (dòng thừa)": int(key_full.duplicated().sum()),
        "trùng mẫu mô tả+yêu cầu (dòng thừa)": int(key_tpl[df.job_description.str.len() >= 100].duplicated().sum()),
        "mô tả <10 từ & yêu cầu <5 từ": int(((desc_w < 10) & (req_w < 5)).sum()),
        "quyền lợi rỗng": int((ben_w == 0).sum()),
        "yêu cầu rỗng": int((req_w == 0).sum()),
        "trung vị số từ (mô tả/yêu cầu/quyền lợi)": [int(desc_w.median()), int(req_w.median()), int(ben_w.median())],
        "ngành: số giá trị khác nhau": int(df.job_industry.nunique()),
        "học vấn: số giá trị": int(df.education_level.nunique()),
        "cấp bậc: số giá trị": int(df.job_position.nunique()),
        "hình thức: số giá trị": int(df.job_type.nunique()),
    }
    if clean:
        st["tin có SĐT/email (đã che)"] = int(allt.str.contains(PII).sum())
        st["lương dạng số"] = int(df.salary_min_m.notna().sum())
        st["lương thỏa thuận"] = int(df.salary_negotiable.sum())
        st["nhận ra ≥1 tỉnh/thành"] = int((df.provinces.str.len() > 0).sum())
        st["ngành chính: số giá trị"] = int(df.industry_primary.nunique())
        st["ngành chính rõ (khác Chưa xác định/Khác)"] = int(df.industry_primary.notna().sum())
        st["có số năm kinh nghiệm trong văn bản"] = int(df.exp_years_text.notna().sum())
        st["tiếng Anh"] = int((df.lang == "en").sum())
        st["trùng VietJobs"] = int(df.in_vietjobs.sum())
    else:
        phone = allt.str.contains(r"(?:\+84|\b0)(?:3|5|7|8|9)\d(?:[\s.]?\d){7}\b", regex=True)
        email = allt.str.contains(r"[\w.+-]+@[\w-]+\.[\w.]+", regex=True)
        st["tin có SĐT/email"] = int((phone | email).sum())
        sal = low(df.salary)
        st["lương dạng số"] = int(sal.str.contains(r"\d", regex=True).sum() - sal.isin(["0 vnd"]).sum())
        st["vị trí: số giá trị"] = int(df.location.nunique())
    return st


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--input", type=Path, default=ROOT / "data" / "tinix" / "data.parquet")
    ap.add_argument("--vietjobs", type=Path, default=ROOT / "data" / "vietjobs" / "VietJobs.csv")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "tinix" / "clean.parquet")
    args = ap.parse_args()
    t0 = time.time()
    raw = pd.read_parquet(args.input)
    for c in (
        "job_title",
        "company_name",
        "salary",
        "location",
        "job_type",
        "job_industry",
        "experience_level",
        "education_level",
        "job_position",
        *TEXT,
    ):
        raw[c] = nfc(raw[c])
    report = {"trước": stats(raw, "gốc (sau chuẩn hóa khoảng trắng)", clean=False), "các bước": []}
    df = raw

    def step(name: str, keep: pd.Series) -> None:
        nonlocal df
        report["các bước"].append({"bước": name, "bỏ": int((~keep).sum()), "còn": int(keep.sum())})
        df = df[keep].copy()
        print(f"{name}: bỏ {int((~keep).sum()):,}, còn {len(df):,}", flush=True)

    step(
        "bỏ trùng y hệt", ~(low(df.job_title) + "|" + low(df.company_name) + "|" + low(df.job_description)).duplicated()
    )
    df = df.sort_values("year", ascending=False, kind="stable")
    tpl = low(df.job_description) + "|" + low(df.requirements)
    step("bỏ trùng mẫu mô tả+yêu cầu (giữ năm mới nhất)", ~(tpl.duplicated() & (df.job_description.str.len() >= 100)))
    dw, rw = df.job_description.str.split().str.len(), df.requirements.str.split().str.len()
    step("bỏ tin quá ngắn", ~((dw < 10) & (rw < 5)))
    df = df.sort_values("id").reset_index(drop=True)

    for c in TEXT:
        df[c] = df[c].map(mask_pii)
    sal = df.salary.map(parse_salary)
    df["salary_min_m"] = [s[0] for s in sal]
    df["salary_max_m"] = [s[1] for s in sal]
    df["salary_negotiable"] = [s[2] for s in sal]
    df["salary_currency"] = [s[3] for s in sal]
    df["provinces"] = df.location.map(provinces)
    inds = df.job_industry.map(lambda s: [p.strip() for p in s.split(" / ") if p.strip()])
    df["industries"] = inds
    df["industry_primary"] = inds.map(lambda xs: xs[0] if xs and xs[0].lower() not in NONE_IND else None)
    df["education"] = df.education_level.map(lambda s: EDU.get(s.lower(), s.lower()))
    df["position"] = df.job_position.str.lower().replace({"": None, "chưa cập nhật": None})
    df["job_type_norm"] = df.job_type.str.lower().replace({"không": None, "chưa xác định": None, "khác": None})
    txt = (df.job_description + " " + df.requirements).str.lower()
    df["exp_years_text"] = pd.to_numeric(
        txt.str.extract(r"(\d+)\s*(?:\+\s*)?(?:-\s*\d+\s*)?năm\s+(?:kinh nghiệm|kn)\b", expand=False), errors="coerce"
    )
    df["lang"] = np.where(
        df.job_description.map(lambda s: len(VI_CHARS.findall(s[:2000])) / max(1, sum(ch.isalpha() for ch in s[:2000])))
        < 0.02,
        "en",
        "vi",
    )
    df["in_vietjobs"] = False
    if args.vietjobs.exists():
        vj = pd.read_csv(args.vietjobs, usecols=["description"])
        key = lambda s: s.fillna("").astype(str).str.lower().str.replace(r"\W+", " ", regex=True).str.strip().str[:200]  # noqa: E731
        vset = set(key(vj.description)) - {""}
        df["in_vietjobs"] = key(df.job_description).isin(vset) & (df.job_description.str.len() > 50)
    df = df.rename(columns={"salary": "salary_raw", "location": "location_raw", "experience_level": "experience_raw"})
    df = df.drop(columns=["job_position", "job_type", "education_level"])
    report["sau"] = stats(
        df.rename(
            columns={"location_raw": "location", "salary_raw": "salary", "experience_raw": "experience_level"}
        ).assign(
            job_position=df.position.fillna(""), job_type=df.job_type_norm.fillna(""), education_level=df.education
        ),
        "sau làm sạch",
        clean=True,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(args.out)
    rp = args.out.with_name("clean_report.json")
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ghi {args.out} ({len(df):,} tin) và {rp}; {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
