"""Chuyển gói dữ liệu mẫu (mô hình 2 sheet cũ) sang mẫu INPUT chuẩn v1.1 để thử hệ thống.
Chạy: python tools/make_sample_package.py <goi_cu.zip> <goi_moi.zip>"""
import datetime as dt, hashlib, pathlib, subprocess, sys, tempfile, zipfile
import openpyxl

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_template as B

src_zip, out_zip = sys.argv[1], sys.argv[2]
tmp = pathlib.Path(tempfile.mkdtemp())
with zipfile.ZipFile(src_zip) as z:
    z.extractall(tmp / "src")
src = tmp / "src"
wb = openpyxl.load_workbook(src / "metadata.xlsx")

def rows(name):
    return [r for r in wb[name].iter_rows(min_row=5, values_only=True) if r[0] and not str(r[0]).upper().startswith(("TỔNG", "TONG"))]

def d(s): return dt.date.fromisoformat(str(s)[:10])
def sha(p): return hashlib.sha256((src / p).read_bytes()).hexdigest()
S44 = {"Order 1a": "ORDER_1A", "Order 1b": "ORDER_1B", "Order 2": "ORDER_2", "Special": "SPECIAL"}
MOC = {"Chart_Datum": "ZERO_HAI_DO", "MSL": "MSL"}

dots_src, nguon_src = rows("1_DOT_KHAO_SAT"), rows("2_DANH_SACH_NGUON")
da_codes, kv_codes = {}, {}
for r in dots_src:
    da_codes.setdefault(r[3], f"DA_{len(da_codes)+1:02d}")
    kv_codes.setdefault(r[4], f"KV_{len(kv_codes)+1:02d}")

def s44_of_dot(ma):
    vals = [S44[n[13]] for n in nguon_src if n[2] == ma]
    return max(set(vals), key=vals.count)

DU_AN = [[code, ten, next(r[2] for r in dots_src if r[3] == ten), None, None] for ten, code in da_codes.items()]
KHU_VUC = [[code, ten, None, None] for ten, code in kv_codes.items()]
DOT, dot_s44, dot_moc = [], {}, {}
for r in dots_src:
    ma = r[0]
    s44 = s44_of_dot(ma); dot_s44[ma] = s44; dot_moc[ma] = MOC[r[9]]
    pp = "MBES" if str(r[6]).startswith("MBES") else "SBES"
    DOT.append([ma, r[1], da_codes[r[3]], kv_codes[r[4]], r[2], r[5], r[6], pp, d(r[7]), d(r[8]), "EPSG:4326", MOC[r[9]], s44,
                None, None, "04_Ho_so_QC/Bao_cao_nghiem_thu_QC_S2025_03.pdf" if ma == "S2025-03" else None, r[10]])
NGUON = []
for r in nguon_src:
    ma, ten, dot, path, loai_cu = r[0], r[1], r[2], r[3], r[4]
    loai = "XYZ" if loai_cu in ("XYZ", "DAT") else loai_cu
    stem = pathlib.Path(path).stem
    vai = "KHAI_BAO" if stem.startswith("Tuyen_Do") else ("DOI_TUONG" if stem.startswith(("Vung_CATZOC", "Chuong_Ngai")) else "DO_TRUC_TIEP")
    qz = "SAU_DUONG" if vai == "DO_TRUC_TIEP" else "KHONG_AD"
    s44 = S44[r[13]]
    tai_lieu = "04_Ho_so_QC/Footprint_Khao_Sat_S2025_03.geojson" if stem.startswith("Vung_CATZOC") else None
    NGUON.append([ma, dot, ten, loai, vai, path, d(r[8]), None, qz, None if MOC[r[6]] == dot_moc[dot] else MOC[r[6]],
                  None if s44 == dot_s44[dot] else s44, r[14], None, tai_lieu, sha(path), None])

out_dir = tmp / "out"; out_dir.mkdir()
B.build(str(out_dir / "metadata.xlsx"), {"DU_AN": DU_AN, "KHU_VUC": KHU_VUC, "DOT_KHAO_SAT": DOT, "NGUON_DU_LIEU": NGUON})
subprocess.run([sys.executable, "/mnt/skills/public/xlsx/scripts/recalc.py", str(out_dir / "metadata.xlsx"), "180"], check=True, capture_output=True)
with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(out_dir / "metadata.xlsx", "metadata.xlsx")
    for p in sorted(src.rglob("*")):
        if p.is_file() and p.name not in ("metadata.xlsx", "metadata_manifest.xlsx"):
            z.write(p, str(p.relative_to(src)))
print("Đã tạo", out_zip)
# xác nhận cột kiem_tra của chính mẫu chấp nhận gói này
wv = openpyxl.load_workbook(out_dir / "metadata.xlsx", data_only=True)
for sheet, col, n in (("DOT_KHAO_SAT", "R", len(DOT)), ("NGUON_DU_LIEU", "Q", len(NGUON))):
    print(sheet, [wv[sheet][f"{col}{4+i}"].value for i in range(n)])
