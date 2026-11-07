"""Kiểm tra gói (bước 2 wizard) và lưu nháp (bước 3). Kiểm tra KHÔNG ghi CSDL nghiệp vụ."""
import datetime as dt
import shutil
import traceback
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from catalog import domains as D
from catalog.models import (DotKhaoSat, DuAn, KhuVuc, LanNhap, NguonDuLieu, PhienBanNguon, Tep)
from catalog.services.audit import log
from . import readers as R
from .package import PackageError, safe_extract, sha256_file
from .template import issue, read_workbook, validate_dot, validate_nguon

DOT_DIFF = {"ten_dot": "ten", "don_vi_thuc_hien": "don_vi_thuc_hien", "tau_khao_sat": "tau", "thiet_bi": "thiet_bi",
            "phuong_phap": "phuong_phap", "he_toa_do_epsg": "he_toa_do", "moc_do_sau": "moc_do_sau", "cap_s44": "cap_s44"}


def staging_dir(lan_id):
    return Path(settings.STAGING_ROOT) / str(lan_id)


def _iso(v):
    if isinstance(v, dt.datetime):      # Excel trả datetime; datetime là lớp con của date nên phải xét trước
        return v.date().isoformat()
    return v.isoformat() if isinstance(v, dt.date) else v


def _split(v):
    return [p.strip() for p in str(v).split(",") if p.strip()] if v else []


def _round(v):
    return None if v is None else round(float(v), 4)


def _files_for(loai, root, rel):
    """(đường dẫn chính, [(rel, vai)]) hoặc ném R.ReadError."""
    main = (root / rel)
    try:
        main.resolve().relative_to(root.resolve())
    except ValueError:
        raise R.ReadError("Đường dẫn trỏ ra ngoài gói.")
    if loai == "TIN":
        if not main.is_dir():
            raise R.ReadError("TIN phải là đường dẫn tới thư mục TIN trong gói.")
        files = [(str(f.relative_to(root)).replace("\\", "/"), Tep.CHINH) for f in sorted(main.rglob("*")) if f.is_file()]
        hull = main.parent / f"{main.name}_hull.shp"
        if hull.exists():
            files += [(str(f.relative_to(root)).replace("\\", "/"), Tep.PHU) for f in R.sidecars(hull)]
        return main, files
    if not main.exists() or not main.is_file():
        raise R.ReadError("Tệp không có trong gói (sai đường dẫn hoặc thiếu tệp).")
    if main.stat().st_size == 0:
        raise R.ReadError("Tệp rỗng (0 byte).")
    if main.suffix.lower() not in R.EXT.get(loai, set()):
        raise R.ReadError(f"Đuôi tệp '{main.suffix}' không khớp loai_nguon={loai}.")
    files = [(rel, Tep.CHINH)]
    if loai == "SHP":
        files = [(str(f.relative_to(root)).replace("\\", "/"), Tep.CHINH if f == main else Tep.PHU) for f in R.sidecars(main)]
    elif loai in ("XYZ", "TIF"):
        files += [(str(f.relative_to(root)).replace("\\", "/"), Tep.PHU) for f in main.parent.iterdir()
                  if f.is_file() and f.stem == main.stem and f != main and f.suffix.lower() in (".prj", ".aux", ".xml", ".tfw")]
    elif loai == "ENC":
        files += [(str(f.relative_to(root)).replace("\\", "/"), Tep.PHU) for f in sorted(main.parent.iterdir())
                  if f.is_file() and f.stem == main.stem and f != main and f.suffix[1:].isdigit()]
    return main, files


def _read(loai, main, declared_code, quy_uoc_z):
    if loai == "ENC":
        return R.read_enc(main)
    srs = R.resolve_srs(declared_code, main if loai != "TIN" else main.parent / f"{main.name}_hull.shp")
    if loai == "XYZ":
        return R.read_xyz(main, srs, quy_uoc_z)
    if loai == "TIF":
        return R.read_raster(main, srs, quy_uoc_z)
    if loai == "SHP":
        return R.read_vector(main, srs)
    if loai == "TIN":
        return R.read_tin(main, main.parent / f"{main.name}_hull.shp", srs)
    raise R.ReadError(f"Chưa hỗ trợ loại {loai}.")


def check_import(lan):
    stage = staging_dir(lan.id)
    root = stage / "files"
    if root.exists():
        shutil.rmtree(root)
    rep = {"goi": {"ten": lan.ten_goi, "kich_thuoc": lan.kich_thuoc, "sha256": lan.sha256_goi, "so_tep": 0},
           "loi_goi": [], "du_an": [], "khu_vuc": [], "dot": [], "nguon": [], "tep_khong_khai_bao": [],
           "tong": {"nguon": 0, "loi": 0, "canh_bao": 0, "co_loi_chan": True}}
    try:
        rel_files = safe_extract(stage / "package.zip", root)
    except PackageError as e:
        rep["loi_goi"].append(issue("LOI", "GOI-KHONG-HOP-LE", str(e)))
        return _finish(lan, rep)
    rep["goi"]["so_tep"] = len(rel_files)
    meta = root / "metadata.xlsx"
    if not meta.exists():
        rep["loi_goi"].append(issue("LOI", "GOI-THIEU-METADATA", "Không có metadata.xlsx ở gốc gói ZIP."))
        return _finish(lan, rep)
    data, errs = read_workbook(meta)
    rep["loi_goi"] += errs
    if any(e["ma_kt"] in ("XLSX-THIEU-SHEET", "XLSX-THIEU-COT", "XLSX-KHONG-DOC") for e in errs):
        return _finish(lan, rep)

    user = lan.nguoi_nhap
    is_admin = bool(user and user.is_admin_role)
    da_db = {d.ma: d for d in DuAn.objects.all()}
    kv_db = {k.ma: k for k in KhuVuc.objects.all()}

    # ---- DU_AN / KHU_VUC (tùy chọn)
    sheet_da, sheet_kv = {}, {}
    for r in data["DU_AN"]:
        errs_, warns_ = [], []
        if not r["ma_du_an"] or not r["ten_du_an"] or not r["don_vi_chu_tri"]:
            errs_.append(issue("LOI", "THIEU", "ma_du_an, ten_du_an, don_vi_chu_tri bắt buộc."))
        moi = r["ma_du_an"] not in da_db
        if moi and not is_admin:
            warns_.append(issue("CANH_BAO", "CHI-QUAN-TRI-TAO", "Chỉ quản trị mới tạo được dự án mới: dòng này bị bỏ qua."))
        elif moi:
            sheet_da[r["ma_du_an"]] = r
        rep["du_an"].append({"dong": r["_dong"], "ma": r["ma_du_an"], "ten": r["ten_du_an"], "moi": moi and is_admin,
                             "du_lieu": {k: _iso(v) for k, v in r.items() if not k.startswith("_")}, "loi": errs_, "canh_bao": warns_})
    for r in data["KHU_VUC"]:
        errs_, warns_ = [], []
        if not r["ma_khu_vuc"] or not r["ten_khu_vuc"]:
            errs_.append(issue("LOI", "THIEU", "ma_khu_vuc, ten_khu_vuc bắt buộc."))
        moi = r["ma_khu_vuc"] not in kv_db
        if moi and not is_admin:
            warns_.append(issue("CANH_BAO", "CHI-QUAN-TRI-TAO", "Chỉ quản trị mới tạo được khu vực mới: dòng này bị bỏ qua."))
        elif moi:
            sheet_kv[r["ma_khu_vuc"]] = r
        rep["khu_vuc"].append({"dong": r["_dong"], "ma": r["ma_khu_vuc"], "ten": r["ten_khu_vuc"], "moi": moi and is_admin,
                               "du_lieu": {k: _iso(v) for k, v in r.items() if not k.startswith("_")}, "loi": errs_, "canh_bao": warns_})

    # ---- DOT_KHAO_SAT
    dot_batch, dot_info = {}, {}      # dot_info[ma] = (ngay_bd, ngay_kt, he_toa_do, khu_vuc_ma)
    for r in data["DOT_KHAO_SAT"]:
        errs_, warns_, d1, d2 = validate_dot(r)
        ma = r["ma_dot"]
        if ma in dot_batch:
            errs_.append(issue("LOI", "TRUNG-MA", f"Trùng ma_dot '{ma}' trong sheet."))
        if r["ma_du_an"] and r["ma_du_an"] not in da_db and r["ma_du_an"] not in sheet_da:
            errs_.append(issue("LOI", "FK-DU-AN", f"ma_du_an '{r['ma_du_an']}' chưa có trong hệ thống" + ("" if is_admin else " (nhờ quản trị thêm dự án)") + ".", "ma_du_an"))
        if r["ma_khu_vuc"] and r["ma_khu_vuc"] not in kv_db and r["ma_khu_vuc"] not in sheet_kv:
            errs_.append(issue("LOI", "FK-KHU-VUC", f"ma_khu_vuc '{r['ma_khu_vuc']}' chưa có trong hệ thống" + ("" if is_admin else " (nhờ quản trị thêm khu vực)") + ".", "ma_khu_vuc"))
        old = DotKhaoSat.objects.filter(ma=ma).first() if ma else None
        if old:
            diffs = [c for c, f in DOT_DIFF.items() if r.get(c) is not None and r[c] != getattr(old, f)]
            if diffs:
                warns_.append(issue("CANH_BAO", "DOT-DA-CO-KHAC", f"Đợt đã có trong hệ thống, các trường khác bị bỏ qua (không ghi đè): {', '.join(diffs)}."))
            d1, d2 = old.ngay_bat_dau, old.ngay_ket_thuc
            dot_info[ma] = (d1, d2, old.he_toa_do, old.khu_vuc.ma)
        elif ma:
            dot_info[ma] = (d1, d2, r.get("he_toa_do_epsg"), r.get("ma_khu_vuc"))
        if ma:
            dot_batch[ma] = r
        rep["dot"].append({"dong": r["_dong"], "ma": ma, "ten": r["ten_dot"], "moi": old is None,
                           "du_lieu": {k: _iso(v) for k, v in r.items() if not k.startswith("_")}, "loi": errs_, "canh_bao": warns_})

    # ---- NGUON_DU_LIEU
    batch_ma = {r["ma_nguon"] for r in data["NGUON_DU_LIEU"] if r["ma_nguon"]}
    seen_ma, seen_hash, declared_files = set(), {}, {"metadata.xlsx"}
    for r in data["NGUON_DU_LIEU"]:
        errs_, warns_, loai, vai, d = validate_nguon(r)
        ma, ma_dot = r["ma_nguon"], r["ma_dot"]
        item = {"dong": r["_dong"], "ma": ma, "ten": r["ten_nguon"], "loai": loai, "vai_tro": vai, "dot": ma_dot,
                "phien_ban_moi": 1, "tep": [], "thong_tin": None,
                "du_lieu": {k: _iso(v) for k, v in r.items() if not k.startswith("_")}}
        item["du_lieu"]["ma_nguon_goc"] = _split(r["ma_nguon_goc"])
        item["du_lieu"]["tai_lieu_kem"] = _split(r["tai_lieu_kem"])
        if ma in seen_ma:
            errs_.append(issue("LOI", "TRUNG-MA", f"Trùng ma_nguon '{ma}' trong sheet."))
        seen_ma.add(ma)
        # đợt
        info = dot_info.get(ma_dot) if ma_dot else None
        if ma_dot and ma_dot not in dot_info:
            errs_.append(issue("LOI", "FK-DOT", f"ma_dot '{ma_dot}' không có trong DOT_KHAO_SAT của gói và chưa có trong hệ thống.", "ma_dot"))
        # nguồn đã tồn tại
        ng = NguonDuLieu.objects.filter(ma=ma).select_related("dot").first() if ma else None
        if ng:
            if (ng.dot.ma if ng.dot else None) != ma_dot or ng.loai != loai:
                errs_.append(issue("LOI", "NGUON-DA-CO-KHAC", "ma_nguon đã tồn tại với đợt hoặc loại khác. Dùng mã mới."))
            if user and not is_admin and ng.tao_boi_id != user.id:
                errs_.append(issue("LOI", "NGUON-CUA-NGUOI-KHAC", "Nguồn thuộc người nhập khác: không thể tạo phiên bản mới."))
            item["phien_ban_moi"] = (ng.phien_ban.aggregate(m=Max("so_phien_ban"))["m"] or 0) + 1
        # ngày so với đợt
        if d and info and info[0] and info[1] and not (info[0] <= d <= info[1]):
            warns_.append(issue("CANH_BAO", "NGAY-NGOAI-DOT", f"ngay_do {d:%d/%m/%Y} nằm ngoài thời gian đợt ({info[0]:%d/%m/%Y}–{info[1]:%d/%m/%Y}).", "ngay_do"))
        # tệp & đọc dữ liệu
        if not errs_ or all(e["ma_kt"] not in ("DUONG-DAN-KHONG-TUONG-DOI", "THIEU", "GIA-TRI-NGOAI-DANH-MUC") for e in errs_):
            try:
                main, files = _files_for(loai, root, r["duong_dan_trong_goi"])
                declared = r["epsg_nguon"] or (info[2] if info else None)
                res = _read(loai, main, declared, r["quy_uoc_z"])
                tep_list = []
                for rel, vai_t in files:
                    p = root / rel
                    tep_list.append({"duong_dan": rel, "vai": vai_t, "kich_thuoc": p.stat().st_size, "sha256": sha256_file(p)})
                    declared_files.add(rel)
                item["tep"] = tep_list
                main_sha = next((t["sha256"] for t in tep_list if t["duong_dan"] == r["duong_dan_trong_goi"]), tep_list[0]["sha256"] if tep_list else "")
                if r["sha256"] and main_sha and r["sha256"].lower() != main_sha:
                    errs_.append(issue("LOI", "SHA256-KHONG-KHOP", "sha256 khai báo không khớp tệp trong gói (tệp bị sửa hoặc hỏng).", "sha256"))
                dup = Tep.objects.filter(sha256=main_sha, vai=Tep.CHINH).exclude(phien_ban__nguon__ma=ma).select_related("phien_ban__nguon").first() if main_sha else None
                if dup:
                    warns_.append(issue("CANH_BAO", "TRUNG-NOI-DUNG", f"Nội dung trùng với nguồn đã có: {dup.phien_ban.nguon.ma}."))
                if main_sha in seen_hash and main_sha:
                    warns_.append(issue("CANH_BAO", "TRUNG-NOI-DUNG-TRONG-GOI", f"Nội dung trùng với nguồn {seen_hash[main_sha]} trong cùng gói."))
                seen_hash.setdefault(main_sha, ma)
                fp = res["footprint"]
                item["thong_tin"] = {"so_doi_tuong": res["so_doi_tuong"], "z_min": _round(res["z_min"]), "z_max": _round(res["z_max"]),
                                     "crs": res["crs"], "bbox": res["bbox"], "footprint_wkt": fp.wkt, "dien_tich_deg2": fp.area,
                                     "thong_ke": res["thong_ke"], "xem_truoc": res["xem_truoc"]}
                warns_ += [issue("CANH_BAO", "DU-LIEU", w) for w in res["canh_bao"]]
                kv = kv_db.get(info[3]) if info else None
                if kv and kv.ranh and not fp.intersects(kv.ranh):
                    warns_.append(issue("CANH_BAO", "NGOAI-RANH-KHU-VUC", f"Footprint nằm ngoài ranh khu vực {kv.ma} đã khai báo."))
            except R.ReadError as e:
                errs_.append(issue("LOI", "DOC-DU-LIEU", str(e)))
            except Exception as e:  # file hỏng / định dạng lạ
                errs_.append(issue("LOI", "DOC-DU-LIEU", f"Không đọc được dữ liệu: {e}"))
        # nguồn gốc
        for g in _split(r["ma_nguon_goc"]):
            if g == ma:
                errs_.append(issue("LOI", "NGUON-GOC-TU-THAM-CHIEU", "ma_nguon_goc không được trỏ tới chính nó.", "ma_nguon_goc"))
            elif g not in batch_ma and not NguonDuLieu.objects.filter(ma=g).exists():
                errs_.append(issue("LOI", "NGUON-GOC-KHONG-TON-TAI", f"ma_nguon_goc '{g}' không có trong gói và chưa có trong hệ thống.", "ma_nguon_goc"))
        # tài liệu kèm
        for t in _split(r["tai_lieu_kem"]):
            if (root / t).is_file() and (root / t).stat().st_size > 0:
                declared_files.add(t)
            else:
                errs_.append(issue("LOI", "TAI-LIEU-KHONG-TON-TAI", f"Tài liệu kèm '{t}' không có trong gói hoặc rỗng.", "tai_lieu_kem"))
        item["loi"], item["canh_bao"] = errs_, warns_
        rep["nguon"].append(item)

    # báo cáo khảo sát của đợt mới: đính vào nguồn đầu tiên của đợt
    for d in rep["dot"]:
        bc = d["du_lieu"].get("bao_cao")
        if not bc:
            continue
        if (root / bc).is_file() and (root / bc).stat().st_size > 0:
            declared_files.add(bc)
            first = next((n for n in rep["nguon"] if n["dot"] == d["ma"]), None)
            if first and d["moi"] and bc not in first["du_lieu"]["tai_lieu_kem"]:
                first["du_lieu"]["tai_lieu_kem"].append(bc)
        else:
            d["loi"].append(issue("LOI", "BAO-CAO-KHONG-TON-TAI", f"Báo cáo '{bc}' không có trong gói hoặc rỗng.", "bao_cao"))
    rep["tep_khong_khai_bao"] = [f for f in rel_files if f not in declared_files]
    if not rep["nguon"]:
        rep["loi_goi"].append(issue("LOI", "KHONG-CO-NGUON", "Sheet NGUON_DU_LIEU không có dòng dữ liệu nào."))
    return _finish(lan, rep)


def _finish(lan, rep):
    rows = [rep["loi_goi"]] + [x["loi"] for k in ("du_an", "khu_vuc", "dot", "nguon") for x in rep[k]]
    warns = [x["canh_bao"] for k in ("du_an", "khu_vuc", "dot", "nguon") for x in rep[k] if "canh_bao" in x]
    n_err = sum(len(e) for e in rows)
    rep["tong"] = {"nguon": len(rep["nguon"]), "loi": n_err, "canh_bao": sum(len(w) for w in warns), "co_loi_chan": n_err > 0}
    lan.ket_qua = rep
    lan.trang_thai = LanNhap.CHECKED
    lan.finished_at = timezone.now()
    lan.save()
    return rep


# ------------------------------------------------------------------ Lưu nháp
def _store_file(src, sha):
    dest = Path(settings.STORE_ROOT) / sha[:2] / sha
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    return f"{sha[:2]}/{sha}"


class CommitError(Exception):
    pass


@transaction.atomic
def commit_import(lan_id, user):
    from django.contrib.gis.geos import GEOSGeometry
    lan = LanNhap.objects.select_for_update().get(pk=lan_id)
    if lan.trang_thai != LanNhap.CHECKED:
        raise CommitError("Lần nhập chưa ở trạng thái 'Đã kiểm tra'.")
    rep = lan.ket_qua
    if rep["tong"]["co_loi_chan"]:
        raise CommitError("Gói còn lỗi chặn, không thể lưu nháp.")
    root = staging_dir(lan.id) / "files"
    if not root.exists():
        raise CommitError("Vùng tạm của gói đã bị xóa, hãy nhập lại.")
    is_admin = user.is_admin_role
    created = {"du_an": 0, "khu_vuc": 0, "dot": 0, "phien_ban": []}
    if is_admin:
        for x in rep["du_an"]:
            if x["moi"]:
                v = x["du_lieu"]
                DuAn.objects.get_or_create(ma=v["ma_du_an"], defaults=dict(ten=v["ten_du_an"], don_vi_chu_tri=v["don_vi_chu_tri"],
                                           nam=v.get("nam"), ghi_chu=v.get("ghi_chu") or ""))
                created["du_an"] += 1
        for x in rep["khu_vuc"]:
            if x["moi"]:
                v = x["du_lieu"]
                KhuVuc.objects.get_or_create(ma=v["ma_khu_vuc"], defaults=dict(ten=v["ten_khu_vuc"], vung_bien=v.get("vung_bien") or "",
                                             ghi_chu=v.get("ghi_chu") or ""))
                created["khu_vuc"] += 1
    dots = {}
    for x in rep["dot"]:
        v = x["du_lieu"]
        if x["moi"]:
            dots[x["ma"]] = DotKhaoSat.objects.create(
                ma=v["ma_dot"], ten=v["ten_dot"], du_an=DuAn.objects.get(ma=v["ma_du_an"]), khu_vuc=KhuVuc.objects.get(ma=v["ma_khu_vuc"]),
                don_vi_thuc_hien=v["don_vi_thuc_hien"], tau=v["tau_khao_sat"], thiet_bi=v["thiet_bi"], phuong_phap=v["phuong_phap"],
                ngay_bat_dau=dt.date.fromisoformat(v["ngay_bat_dau"]), ngay_ket_thuc=dt.date.fromisoformat(v["ngay_ket_thuc"]),
                he_toa_do=v["he_toa_do_epsg"], moc_do_sau=v["moc_do_sau"], cap_s44=v["cap_s44"],
                tpu_ngang_m=v.get("do_khong_dam_bao_ngang_m"), tpu_dung_m=v.get("do_khong_dam_bao_dung_m"),
                bao_cao=v.get("bao_cao") or "", ghi_chu=v.get("ghi_chu") or "", tao_boi=user)
            created["dot"] += 1
        else:
            dots[x["ma"]] = DotKhaoSat.objects.get(ma=x["ma"])
    pb_by_ma = {}
    for s in rep["nguon"]:
        v = s["du_lieu"]
        dot = dots.get(v["ma_dot"]) if v.get("ma_dot") else None
        ng, _ = NguonDuLieu.objects.get_or_create(ma=s["ma"], defaults=dict(dot=dot, ten=s["ten"], loai=s["loai"], vai_tro=s["vai_tro"], tao_boi=user))
        if ng.vai_tro != s["vai_tro"] or ng.ten != s["ten"]:
            ng.vai_tro, ng.ten = s["vai_tro"], s["ten"]
            ng.save(update_fields=["vai_tro", "ten"])
        so = (ng.phien_ban.aggregate(m=Max("so_phien_ban"))["m"] or 0) + 1
        ti = s["thong_tin"]
        pb = PhienBanNguon.objects.create(
            nguon=ng, so_phien_ban=so, lan_nhap=lan, ngay_do=dt.date.fromisoformat(v["ngay_do"]) if v.get("ngay_do") else None,
            epsg_nguon=v.get("epsg_nguon") or "", quy_uoc_z=v.get("quy_uoc_z") or "", moc_do_sau=v.get("moc_do_sau") or "",
            cap_s44=v.get("cap_s44") or "", catzoc=v.get("catzoc") or "", tai_lieu_kem=v.get("tai_lieu_kem") or [], ghi_chu=v.get("ghi_chu") or "",
            footprint=GEOSGeometry(ti["footprint_wkt"], srid=4326), so_doi_tuong=ti["so_doi_tuong"], z_min=ti["z_min"], z_max=ti["z_max"],
            crs_doc=ti["crs"], thong_ke={**ti["thong_ke"], "xem_truoc": ti.get("xem_truoc")}, nguoi_nhap=user)
        main_rel = v["duong_dan_trong_goi"]
        for t in s["tep"]:
            Tep.objects.create(phien_ban=pb, duong_dan=t["duong_dan"], vai=t["vai"], kich_thuoc=t["kich_thuoc"], sha256=t["sha256"],
                               luu_tru=_store_file(root / t["duong_dan"], t["sha256"]))
        for doc in v.get("tai_lieu_kem") or []:
            p = root / doc
            sha = sha256_file(p)
            Tep.objects.create(phien_ban=pb, duong_dan=doc, vai=Tep.TAI_LIEU, kich_thuoc=p.stat().st_size, sha256=sha, luu_tru=_store_file(p, sha))
        pb_by_ma[s["ma"]] = ng
        created["phien_ban"].append({"nguon": s["ma"], "so_phien_ban": so, "id": pb.id})
        log(user, "PhienBanNguon", pb.id, "NHAP_GOI", nguon=s["ma"], phien_ban=so, lan_nhap=lan.id)
    for s in rep["nguon"]:   # nguồn gốc (lượt 2: mọi nguồn đã tồn tại)
        refs = s["du_lieu"].get("ma_nguon_goc") or []
        if refs:
            NguonDuLieu.objects.get(ma=s["ma"]).nguon_goc.set(NguonDuLieu.objects.filter(ma__in=refs))
    lan.trang_thai = LanNhap.COMMITTED
    lan.save(update_fields=["trang_thai"])
    log(user, "LanNhap", lan.id, "LUU_NHAP", **{k: v for k, v in created.items() if k != "phien_ban"}, so_nguon=len(created["phien_ban"]))
    transaction.on_commit(lambda: shutil.rmtree(staging_dir(lan.id), ignore_errors=True))
    return created


def discard_import(lan, user):
    lan.trang_thai = LanNhap.DISCARDED
    lan.save(update_fields=["trang_thai"])
    shutil.rmtree(staging_dir(lan.id), ignore_errors=True)
    log(user, "LanNhap", lan.id, "HUY_NHAP")


def run_check_safely(lan):
    """Dùng trong worker: không để một gói lỗi làm sập vòng lặp."""
    try:
        lan.trang_thai = LanNhap.CHECKING
        lan.save(update_fields=["trang_thai"])
        check_import(lan)
    except Exception:
        lan.trang_thai = LanNhap.FAILED
        lan.loi_he_thong = traceback.format_exc()[-4000:]
        lan.finished_at = timezone.now()
        lan.save()
