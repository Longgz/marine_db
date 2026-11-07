"""Đọc từng loại nguồn, trả về footprint (EPSG:4326) + thống kê + cảnh báo.
Footprint của XYZ lấy theo Ô LƯỚI CÓ ĐIỂM (không dùng bao lồi) để không nhận vống vùng chưa đo."""
import math
import os
import re
from pathlib import Path

import numpy as np
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from osgeo import gdal, ogr, osr

gdal.UseExceptions(); ogr.UseExceptions(); osr.UseExceptions()


class ReadError(Exception):
    pass


EXT = {"XYZ": {".xyz", ".dat", ".csv", ".txt"}, "TIF": {".tif", ".tiff"}, "SHP": {".shp"}, "ENC": {".000"}}
SENTINELS = (-9999.0, 9999.0, -99999.0, 99999.0, -999.0, 1e30, -1e30)


def _trad(srs):
    s = srs.Clone()
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s

WGS84 = osr.SpatialReference(); WGS84.ImportFromEPSG(4326); WGS84 = _trad(WGS84)


def srs_from_code(code):
    if not code or not code.startswith("EPSG:"):
        return None
    s = osr.SpatialReference(); s.ImportFromEPSG(int(code.split(":")[1]))
    return _trad(s)


def srs_from_prj(path):
    p = Path(path).with_suffix(".prj")
    if not p.exists():
        return None
    try:
        s = osr.SpatialReference(); s.ImportFromWkt(p.read_text(errors="ignore").strip())
        return _trad(s)
    except Exception:
        return None


def resolve_srs(declared_code, data_path):
    """declared_code: 'EPSG:xxxx' hoặc 'KHAC_PRJ' hoặc ''."""
    if declared_code == "KHAC_PRJ":
        s = srs_from_prj(data_path)
        if s is None:
            raise ReadError("Khai báo KHAC_PRJ nhưng không tìm thấy tệp .prj cùng tên với file dữ liệu.")
        return s
    return srs_from_code(declared_code)


def crs_label(srs):
    if srs is None:
        return ""
    try:
        srs.AutoIdentifyEPSG()
    except Exception:
        pass
    code = srs.GetAuthorityCode(None)
    return f"EPSG:{code}" if code else (srs.GetName() or "CRS tùy biến")


def same_crs(a, b):
    try:
        return bool(a.IsSame(b))
    except Exception:
        return False


def _rect(xa, ya, xb, yb):
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for pt in ((xa, ya), (xb, ya), (xb, yb), (xa, yb), (xa, ya)):
        ring.AddPoint_2D(*pt)
    poly = ogr.Geometry(ogr.wkbPolygon); poly.AddGeometry(ring)
    return poly


def finish_geom(geom, srs, buffer_deg=0.0):
    """ogr geometry (hệ srs) → MultiPolygon GEOS EPSG:4326 hợp lệ."""
    if srs is None:
        raise ReadError("Không xác định được hệ tọa độ (thiếu CRS và không khai báo epsg).")
    g = geom.Clone()
    srs = _trad(srs)
    if not same_crs(srs, WGS84):
        g.Transform(osr.CoordinateTransformation(srs, WGS84))
    if buffer_deg:
        g = g.Buffer(buffer_deg)
    geos = GEOSGeometry(g.ExportToWkt(), srid=4326)
    if not geos.valid:
        geos = geos.buffer(0)
    if geos.geom_type == "Polygon":
        geos = MultiPolygon(geos, srid=4326)
    if geos.geom_type != "MultiPolygon" or geos.empty:
        raise ReadError("Không tạo được footprint dạng đa giác.")
    return geos


def _result(**kw):
    base = {"footprint": None, "so_doi_tuong": None, "z_min": None, "z_max": None, "crs": "", "bbox": None,
            "canh_bao": [], "loi": [], "xem_truoc": None, "thong_ke": {}}
    base.update(kw)
    return base


# ------------------------------------------------------------------ XYZ
def _parse_lines(lines):
    out, bad = [], 0
    for ln in lines:
        parts = re.split(r"[,\s;]+", ln.strip())
        if len(parts) < 3:
            bad += 1; continue
        try:
            out.append((float(parts[0]), float(parts[1]), float(parts[2])))
        except ValueError:
            bad += 1
    return out, bad


def grid_footprint(x, y):
    """Hợp các ô lưới có điểm, trả ogr geometry (hệ gốc) + kích thước ô."""
    x0, y0 = float(x.min()), float(y.min())
    sx, sy = max(float(x.max()) - x0, 1e-12), max(float(y.max()) - y0, 1e-12)
    span = max(sx, sy)
    spacing = math.sqrt(sx * sy / len(x))
    cell = min(max(span / 250.0, 3.0 * spacing), span / 20.0)
    ix = np.floor((x - x0) / cell).astype(np.int64)
    iy = np.floor((y - y0) / cell).astype(np.int64)
    keys = np.unique(ix * 100000 + iy)
    cx, cy = keys // 100000, keys % 100000
    mp = ogr.Geometry(ogr.wkbMultiPolygon)
    order = np.lexsort((cx, cy))
    cx, cy = cx[order], cy[order]
    start = 0
    for i in range(1, len(cx) + 1):   # gộp các ô liên tiếp trên cùng một hàng thành một hình chữ nhật
        if i == len(cx) or cy[i] != cy[i - 1] or cx[i] != cx[i - 1] + 1:
            mp.AddGeometry(_rect(x0 + cx[start] * cell, y0 + cy[start] * cell,
                                 x0 + (cx[i - 1] + 1) * cell, y0 + (cy[i - 1] + 1) * cell))
            start = i
    return mp.UnionCascaded(), cell


def read_xyz(path, srs, quy_uoc_z):
    if srs is None:
        raise ReadError("Thiếu hệ tọa độ: khai báo he_toa_do_epsg (đợt) hoặc epsg_nguon.")
    chunks, bad_total, header, started, raw_preview = [], 0, 0, False, []
    with open(path, "r", errors="ignore") as f:
        batch = []
        for ln in f:
            if len(raw_preview) < 8:
                raw_preview.append(ln.rstrip("\n")[:160])
            if not ln.strip():
                continue
            if not started:
                rows, bad = _parse_lines([ln])
                if rows:
                    started = True; batch.append(ln)
                else:
                    header += 1
                continue
            batch.append(ln)
            if len(batch) >= 200000:
                r, b = _parse_lines(batch); chunks.append(np.array(r, dtype=np.float64).reshape(-1, 3)); bad_total += b; batch = []
        if batch:
            r, b = _parse_lines(batch); chunks.append(np.array(r, dtype=np.float64).reshape(-1, 3)); bad_total += b
    a = np.vstack(chunks) if chunks else np.zeros((0, 3))
    n = len(a)
    if n < 3:
        raise ReadError("Tệp có ít hơn 3 điểm đọc được (cần ≥ 3 cột số: X Y Z).")
    x, y, z = a[:, 0], a[:, 1], a[:, 2]
    res = _result(so_doi_tuong=int(n), z_min=float(z.min()), z_max=float(z.max()), crs=crs_label(srs),
                  bbox=[float(x.min()), float(y.min()), float(x.max()), float(y.max())])
    res["xem_truoc"] = {"dong_dau": raw_preview, "so_dong_tieu_de": header,
                        "diem_dau": [[round(float(v), 6) for v in row] for row in a[:5]]}
    st = res["thong_ke"] = {"dong_loi_bo_qua": bad_total}
    if bad_total:
        res["canh_bao"].append(f"{bad_total} dòng không đọc được (không đủ 3 số) đã bị bỏ qua.")
    if srs.IsGeographic():
        if np.abs(y).max() > 90 or np.abs(x).max() > 180:
            raise ReadError("Tọa độ vượt phạm vi kinh/vĩ độ (|Y|>90 hoặc |X|>180): nghi đảo cột X/Y hoặc sai hệ tọa độ.")
    neg = float((z < 0).mean())
    st["ti_le_z_am"] = round(neg, 4)
    if quy_uoc_z == "SAU_DUONG" and neg > 0.9:
        res["canh_bao"].append(f"Khai báo Z là độ sâu dương, nhưng {neg:.0%} giá trị Z âm: nghi nhầm dấu Z.")
    if quy_uoc_z == "Z_CAO_DO" and neg < 0.1:
        res["canh_bao"].append(f"Khai báo Z là cao độ (âm = dưới mốc), nhưng {1-neg:.0%} giá trị Z dương: nghi nhầm dấu Z.")
    sent = int(np.isin(z, SENTINELS).sum())
    if sent:
        res["canh_bao"].append(f"{sent} điểm mang giá trị NoData quy ước (vd -9999).")
    if np.abs(z).max() > 12000:
        res["canh_bao"].append("Có độ sâu vượt 12000 m: kiểm tra đơn vị / dữ liệu lỗi.")
    if n <= 3_000_000:
        dup = int(n - len(np.unique(x + 1j * y)))
        st["diem_trung_toa_do"] = dup
        if dup > 0.01 * n:
            res["canh_bao"].append(f"{dup} điểm trùng tọa độ ({dup/n:.1%}).")
    geom, cell = grid_footprint(x, y)
    st["kich_thuoc_o_luoi"] = cell
    res["footprint"] = finish_geom(geom, srs)
    return res


# ------------------------------------------------------------------ Raster
def read_raster(path, srs_declared, quy_uoc_z):
    ds = gdal.Open(str(path))
    proj = ds.GetProjection()
    srs_file = _trad(osr.SpatialReference(wkt=proj)) if proj else None
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    W, H = ds.RasterXSize, ds.RasterYSize
    res = _result()
    if srs_file is None and srs_declared is None:
        raise ReadError("Raster không có CRS và cũng không khai báo epsg.")
    srs = srs_file or srs_declared
    if srs_file is None:
        res["canh_bao"].append("Raster không nhúng CRS: dùng hệ tọa độ khai báo trong Excel.")
    elif srs_declared is not None and not same_crs(srs_file, srs_declared):
        res["canh_bao"].append(f"CRS trong file ({crs_label(srs_file)}) khác khai báo ({crs_label(srs_declared)}). Đang dùng CRS của file.")
    if nodata is None:
        res["canh_bao"].append("Raster chưa khai báo giá trị NoData.")
    n_valid = n_neg = 0
    zmin, zmax = math.inf, -math.inf
    step = max(1, 4_000_000 // max(W, 1))
    for y in range(0, H, step):
        arr = band.ReadAsArray(0, y, W, min(step, H - y)).astype(np.float64)
        m = np.isfinite(arr)
        if nodata is not None:
            m &= arr != nodata
        if m.any():
            v = arr[m]; n_valid += v.size; n_neg += int((v < 0).sum())
            zmin, zmax = min(zmin, float(v.min())), max(zmax, float(v.max()))
    if n_valid == 0:
        raise ReadError("Raster không có pixel hợp lệ (toàn NoData).")
    res.update(so_doi_tuong=int(n_valid), z_min=zmin, z_max=zmax, crs=crs_label(srs))
    gt = ds.GetGeoTransform()
    res["bbox"] = [gt[0], gt[3] + gt[5] * H, gt[0] + gt[1] * W, gt[3]]
    res["thong_ke"] = {"kich_thuoc": [W, H], "ti_le_pixel_hop_le": round(n_valid / (W * H), 4), "nodata": nodata,
                       "do_phan_giai": [gt[1], abs(gt[5])]}
    neg = n_neg / n_valid
    if quy_uoc_z == "SAU_DUONG" and neg > 0.9:
        res["canh_bao"].append(f"Khai báo Z là độ sâu dương, nhưng {neg:.0%} pixel âm: nghi nhầm dấu Z.")
    if quy_uoc_z == "Z_CAO_DO" and neg < 0.1:
        res["canh_bao"].append(f"Khai báo Z là cao độ (âm = dưới mốc), nhưng {1-neg:.0%} pixel dương: nghi nhầm dấu Z.")
    # footprint = vùng pixel hợp lệ (hạ mẫu)
    k = max(W, H) / 1024.0
    w, h = max(1, int(W / max(k, 1))), max(1, int(H / max(k, 1)))
    small = gdal.Translate("", ds, format="MEM", width=w, height=h, bandList=[1], resampleAlg="nearest")
    sarr = small.GetRasterBand(1).ReadAsArray().astype(np.float64)
    mask = np.isfinite(sarr)
    if nodata is not None:
        mask &= sarr != nodata
    mem = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Byte)
    mem.SetGeoTransform(small.GetGeoTransform())
    b = mem.GetRasterBand(1); b.WriteArray(mask.astype("uint8"))
    vds = ogr.GetDriverByName("Memory").CreateDataSource("p")
    lyr = vds.CreateLayer("p", srs=None); lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
    gdal.Polygonize(b, b, lyr, 0)
    mp = ogr.Geometry(ogr.wkbMultiPolygon)
    for f in lyr:
        mp.AddGeometry(f.GetGeometryRef().Clone())
    if mp.GetGeometryCount() == 0:
        raise ReadError("Không tạo được footprint từ raster.")
    geom = mp.UnionCascaded().SimplifyPreserveTopology(abs(small.GetGeoTransform()[1]) * 0.5)
    res["footprint"] = finish_geom(geom, srs)
    return res


# ------------------------------------------------------------------ Vector (SHP)
def sidecars(shp_path):
    p = Path(shp_path)
    return sorted(f for f in p.parent.iterdir() if f.stem == p.stem and f.is_file())


def read_vector(path, srs_declared, expand_deg=0.0003):
    p = Path(path)
    for ext in (".shx", ".dbf"):
        if not p.with_suffix(ext).exists():
            raise ReadError(f"Shapefile thiếu tệp {ext} cùng tên.")
    ds = ogr.Open(str(p))
    layer = ds.GetLayer(0)
    srs_file = layer.GetSpatialRef()
    srs_file = _trad(srs_file) if srs_file is not None else None
    res = _result()
    if srs_file is None and srs_declared is None:
        raise ReadError("Shapefile thiếu .prj và không khai báo epsg.")
    srs = srs_file or srs_declared
    if srs_file is None:
        res["canh_bao"].append("Shapefile thiếu .prj: dùng hệ tọa độ khai báo trong Excel.")
    elif srs_declared is not None and not same_crs(srs_file, srs_declared):
        res["canh_bao"].append(f"CRS trong .prj ({crs_label(srs_file)}) khác khai báo ({crs_label(srs_declared)}). Đang dùng CRS của file.")
    n = layer.GetFeatureCount()
    geoms = [f.GetGeometryRef().Clone() for f in layer if f.GetGeometryRef() is not None]
    if not geoms:
        raise ReadError("Shapefile không có đối tượng hình học.")
    gt = ogr.GT_Flatten(layer.GetGeomType())
    gname = ogr.GeometryTypeToName(layer.GetGeomType())
    if gt in (ogr.wkbPolygon, ogr.wkbMultiPolygon):
        mp = ogr.Geometry(ogr.wkbMultiPolygon)
        for g in geoms:
            if ogr.GT_Flatten(g.GetGeometryType()) == ogr.wkbMultiPolygon:
                for i in range(g.GetGeometryCount()):
                    mp.AddGeometry(g.GetGeometryRef(i).Clone())
            else:
                mp.AddGeometry(g)
        geom = mp.UnionCascaded().Buffer(0)
        footprint = finish_geom(geom, srs)
        note = "hợp các đa giác"
    else:
        gc = ogr.Geometry(ogr.wkbGeometryCollection)
        for g in geoms:
            gc.AddGeometry(g)
        footprint = finish_geom(gc.ConvexHull(), srs, buffer_deg=expand_deg)
        note = f"bao lồi của {gname.lower()} + đệm ~{int(expand_deg*111000)} m"
    env = layer.GetExtent()
    res.update(footprint=footprint, so_doi_tuong=int(n), crs=crs_label(srs), bbox=[env[0], env[2], env[1], env[3]],
               thong_ke={"kieu_hinh_hoc": gname, "cach_tao_footprint": note,
                         "truong": [layer.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(layer.GetLayerDefn().GetFieldCount())]})
    return res


# ------------------------------------------------------------------ ENC (S-57)
def read_enc(path):
    gdal.SetConfigOption("OGR_S57_OPTIONS", "RETURN_PRIMITIVES=OFF,RETURN_LINKAGES=OFF,LNAM_REFS=OFF,UPDATES=APPLY")
    try:
        ds = ogr.Open(str(path))
    except Exception as e:
        raise ReadError(f"Không đọc được ENC (S-57): {e}")
    covr = ds.GetLayerByName("M_COVR")
    if covr is None:
        raise ReadError("ENC không có lớp M_COVR (vùng phủ).")
    def fld(f, name):
        i = f.GetFieldIndex(name)
        return f.GetField(i) if i >= 0 else None
    geom = None
    for f in covr:
        g = f.GetGeometryRef()
        if g is None or fld(f, "CATCOV") not in (None, 1):
            continue
        geom = g.Clone() if geom is None else geom.Union(g)
    if geom is None:
        raise ReadError("M_COVR không có vùng phủ (CATCOV=1).")
    res = _result(crs="EPSG:4326", so_doi_tuong=covr.GetFeatureCount())
    res["footprint"] = finish_geom(geom, WGS84)
    st = res["thong_ke"] = {}
    dsid = ds.GetLayerByName("DSID")
    if dsid is not None:
        for f in dsid:
            st.update(edition=fld(f, "DSID_EDTN"), update=fld(f, "DSID_UPDN"), phat_hanh=fld(f, "DSID_ISDT"))
            break
    zoc = {1: "A1", 2: "A2", 3: "B", 4: "C", 5: "D", 6: "U"}
    q = ds.GetLayerByName("M_QUAL")
    if q is not None:
        vals = [zoc.get(fld(f, "CATZOC")) for f in q]
        vals = [v for v in vals if v]
        if vals:
            st["catzoc_trong_enc"] = sorted(set(vals))
    res["canh_bao"].append("ENC chỉ dùng tham chiếu: vùng phủ M_COVR không chứng minh vùng đã đo.")
    return res


# ------------------------------------------------------------------ TIN (ESRI)
def read_tin(dir_path, hull_path, srs_declared):
    d = Path(dir_path)
    need = ["tnod.adf", "tnxy.adf", "tnz.adf"]
    if not d.is_dir() or not all((d / n).exists() for n in need):
        raise ReadError("Không phải thư mục ESRI TIN (thiếu tnod.adf / tnxy.adf / tnz.adf).")
    if hull_path is None or not Path(hull_path).exists():
        raise ReadError(f"Thiếu tệp đường bao '{d.name}_hull.shp' cùng thư mục cha (xuất từ ArcGIS bằng TinDomain).")
    res = read_vector(hull_path, srs_declared)
    res["canh_bao"].append("Footprint TIN lấy từ tệp hull; z_min/z_max chưa đọc được từ TIN.")
    return res
