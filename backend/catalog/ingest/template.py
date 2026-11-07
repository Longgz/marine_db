"""Đọc và kiểm tra từng dòng của mẫu INPUT chuẩn (metadata.xlsx)."""
import datetime as dt
import re

import openpyxl

from catalog import domains as D

MA_RE = re.compile(r"^[A-Z0-9][A-Z0-9_\-]{1,59}$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")
REQUIRED_SHEETS = {"DOT_KHAO_SAT": D.COT_DOT, "NGUON_DU_LIEU": D.COT_NGUON}
OPTIONAL_SHEETS = {"DU_AN": D.COT_DU_AN, "KHU_VUC": D.COT_KHU_VUC}


def issue(muc, ma_kt, noi_dung, cot=None):
    return {"muc": muc, "ma_kt": ma_kt, "noi_dung": noi_dung, "cot": cot}


def _clean(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def read_workbook(path):
    """Trả (data, loi_cau_truc). data[sheet] = [ {col: value, '_dong': n}, ... ]."""
    errors, data = [], {}
    try:
        wb = openpyxl.load_workbook(path, data_only=False)
    except Exception as e:  # file hỏng / không phải xlsx
        return {}, [issue("LOI", "XLSX-KHONG-DOC", f"Không đọc được metadata.xlsx: {e}")]
    for name, cols in {**REQUIRED_SHEETS, **OPTIONAL_SHEETS}.items():
        if name not in wb.sheetnames:
            if name in REQUIRED_SHEETS:
                errors.append(issue("LOI", "XLSX-THIEU-SHEET", f"Thiếu sheet bắt buộc {name} (sai phiên bản mẫu?)."))
            data[name] = []
            continue
        ws = wb[name]
        header = [str(c.value).strip() if c.value is not None else None for c in ws[1]]
        miss = [c for c in cols if c not in header]
        if miss:
            errors.append(issue("LOI", "XLSX-THIEU-COT", f"Sheet {name} thiếu cột: {', '.join(miss)} (sai phiên bản mẫu?)."))
            data[name] = []
            continue
        idx = {c: header.index(c) for c in cols}
        rows = []
        for n, r in enumerate(ws.iter_rows(min_row=4, values_only=True), start=4):
            vals = {c: _clean(r[i]) if i < len(r) else None for c, i in idx.items()}
            if all(v is None for v in vals.values()):
                continue
            vals["_dong"] = n
            rows.append(vals)
        data[name] = rows
    return data, errors


def _date(row, col, errs, required=True):
    v = row.get(col)
    if v is None:
        if required:
            errs.append(issue("LOI", "NGAY-THIEU", f"{col} bắt buộc.", col))
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    errs.append(issue("LOI", "NGAY-KHONG-PHAI-NGAY-EXCEL", f"{col} phải là ngày Excel (dd/mm/yyyy), đang là chữ: '{v}'.", col))
    return None


def _in(row, col, listname, errs, required=True):
    v = row.get(col)
    if v is None:
        if required:
            errs.append(issue("LOI", "THIEU", f"{col} bắt buộc.", col))
        return None
    if v not in D.codes(listname):
        errs.append(issue("LOI", "GIA-TRI-NGOAI-DANH-MUC", f"{col}='{v}' không thuộc danh mục {listname}.", col))
        return None
    return v


def _ma(row, col, errs):
    v = row.get(col)
    if v is None:
        errs.append(issue("LOI", "THIEU", f"{col} bắt buộc.", col))
    elif not isinstance(v, str) or not MA_RE.match(v):
        errs.append(issue("LOI", "MA-SAI-DINH-DANG", f"{col}='{v}' phải viết HOA, không dấu, không khoảng trắng (chỉ A-Z, 0-9, _ và -).", col))
    return v


def validate_dot(row, today=None):
    today = today or dt.date.today()
    errs, warns = [], []
    _ma(row, "ma_dot", errs)
    for c in ("ten_dot", "ma_du_an", "ma_khu_vuc", "don_vi_thuc_hien", "tau_khao_sat", "thiet_bi"):
        if row.get(c) is None:
            errs.append(issue("LOI", "THIEU", f"{c} bắt buộc.", c))
    _in(row, "phuong_phap", "PHUONG_PHAP", errs)
    _in(row, "he_toa_do_epsg", "HE_TOA_DO", errs)
    moc = _in(row, "moc_do_sau", "MOC_DO_SAU", errs)
    _in(row, "cap_s44", "CAP_S44", errs)
    d1, d2 = _date(row, "ngay_bat_dau", errs), _date(row, "ngay_ket_thuc", errs)
    if d1 and d2 and d2 < d1:
        errs.append(issue("LOI", "NGAY-KET-THUC-TRUOC-BAT-DAU", "ngay_ket_thuc trước ngay_bat_dau."))
    if d2 and d2 > today:
        errs.append(issue("LOI", "NGAY-TUONG-LAI", "ngay_ket_thuc ở tương lai."))
    for c in ("do_khong_dam_bao_ngang_m", "do_khong_dam_bao_dung_m"):
        v = row.get(c)
        if v is not None and not isinstance(v, (int, float)):
            errs.append(issue("LOI", "SO-KHONG-HOP-LE", f"{c} phải là số.", c))
    if moc == "CHUA_RO":
        warns.append(issue("CANH_BAO", "MOC-CHUA-RO", "moc_do_sau chưa rõ: nguồn của đợt này sẽ không được duyệt."))
    return errs, warns, d1, d2


def validate_nguon(row, today=None):
    today = today or dt.date.today()
    errs, warns = [], []
    _ma(row, "ma_nguon", errs)
    for c in ("ten_nguon", "duong_dan_trong_goi"):
        if row.get(c) is None:
            errs.append(issue("LOI", "THIEU", f"{c} bắt buộc.", c))
    loai = _in(row, "loai_nguon", "LOAI_NGUON", errs)
    vai = _in(row, "vai_tro", "VAI_TRO", errs)
    ma_dot = row.get("ma_dot")
    if ma_dot is None and loai != "ENC":
        errs.append(issue("LOI", "THIEU-MA-DOT", "ma_dot bắt buộc (chỉ ENC được để trống).", "ma_dot"))
    d = _date(row, "ngay_do", errs, required=(loai != "ENC"))
    if d and d > today:
        errs.append(issue("LOI", "NGAY-TUONG-LAI", "ngay_do ở tương lai.", "ngay_do"))
    _in(row, "epsg_nguon", "HE_TOA_DO", errs, required=False)
    _in(row, "moc_do_sau", "MOC_DO_SAU", errs, required=False)
    _in(row, "cap_s44", "CAP_S44", errs, required=False)
    _in(row, "catzoc", "CATZOC", errs, required=False)
    qz = _in(row, "quy_uoc_z", "QUY_UOC_Z", errs, required=False)
    path = row.get("duong_dan_trong_goi") or ""
    if re.match(r"^[A-Za-z]:", path) or path.startswith(("/", "\\")) or "\\" in path or ".." in path.split("/"):
        errs.append(issue("LOI", "DUONG-DAN-KHONG-TUONG-DOI", "Đường dẫn phải tương đối trong gói, dùng dấu / (không D:\\, không bắt đầu bằng /, không ..).", "duong_dan_trong_goi"))
    if loai == "ENC" and vai and vai != "THAM_CHIEU":
        errs.append(issue("LOI", "ENC-SAI-VAI-TRO", "ENC phải có vai_tro = THAM_CHIEU.", "vai_tro"))
    if loai in D.CAN_QUY_UOC_Z and qz is None and row.get("quy_uoc_z") is None:
        errs.append(issue("LOI", "THIEU-QUY-UOC-Z", "quy_uoc_z bắt buộc với XYZ / TIF / TIN.", "quy_uoc_z"))
    if loai == "ENC" and row.get("catzoc") is None:
        errs.append(issue("LOI", "THIEU-CATZOC-ENC", "catzoc bắt buộc với ENC.", "catzoc"))
    sha = row.get("sha256")
    if sha is not None and not SHA_RE.match(str(sha)):
        errs.append(issue("LOI", "SHA256-SAI-DINH-DANG", "sha256 phải đủ 64 ký tự hex.", "sha256"))
    if vai == "DO_TRUC_TIEP" and row.get("moc_do_sau") == "CHUA_RO":
        warns.append(issue("CANH_BAO", "MOC-CHUA-RO", "moc_do_sau chưa rõ: nguồn sẽ không được duyệt."))
    return errs, warns, loai, vai, d
