"""Truy vấn không gian: nguồn chồng lấn, kết luận 3 câu hỏi, khoảng trống / vùng cũ, tổng quan."""
import datetime as dt
import json

from django.conf import settings
from django.contrib.gis.geos import GEOSGeometry
from django.db import connection
from django.db.models import Q

from catalog import domains as D
from catalog.models import KhuVuc, PhienBanNguon
from .workflow import danh_gia

S44_ORDER = ["EXCLUSIVE", "SPECIAL", "ORDER_1A", "ORDER_1B", "ORDER_2", "CHUA_DG"]
ZOC_ORDER = ["A1", "A2", "B", "C", "D", "U"]
SHOW = (D.DA_DUYET, D.NHAP, D.CHO_DUYET)


def fetch_all(sql, params=()):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def visible_versions(user, include_draft=True):
    qs = PhienBanNguon.objects.select_related("nguon__dot__khu_vuc", "nguon__dot__du_an")
    q = Q(trang_thai=D.DA_DUYET)
    if include_draft:
        if user.sees_all:
            q |= Q(trang_thai__in=[D.NHAP, D.CHO_DUYET, D.THAY_THE, D.LUU_TRU])
        elif user.is_editor:
            q |= Q(trang_thai__in=[D.NHAP, D.CHO_DUYET], nguoi_nhap=user)
    return qs.filter(q)


def displayed_versions(user, include_draft=True):
    """Mỗi nguồn một phiên bản hiển thị: ưu tiên ĐÃ DUYỆT mới nhất, nếu không có thì bản mới nhất còn hoạt động."""
    best = {}
    for pb in visible_versions(user, include_draft).exclude(trang_thai__in=[D.THAY_THE, D.LUU_TRU]).order_by("nguon_id", "-so_phien_ban"):
        cur = best.get(pb.nguon_id)
        if cur is None or (pb.trang_thai == D.DA_DUYET and cur.trang_thai != D.DA_DUYET):
            best[pb.nguon_id] = pb
    return list(best.values())


def _best(values, order):
    vals = [v for v in values if v in order]
    return min(vals, key=order.index) if vals else None


def run_query(geometry, user, gom_nhap=False):
    gj = json.dumps(geometry)
    g = GEOSGeometry(gj, srid=4326)
    if g.geom_type != "Polygon":
        raise ValueError("Cần một Polygon.")
    pbs = {p.id: p for p in (displayed_versions(user, True) if gom_nhap else visible_versions(user, False).filter(trang_thai=D.DA_DUYET))
           if p.footprint}
    ids = list(pbs)
    Q_ = "ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))"
    base = fetch_all(f"SELECT ST_Area({Q_}::geography)/1e6 AS area", [gj])[0]
    area = float(base["area"])
    over = {r["id"]: float(r["ov"]) for r in fetch_all(f"""
        WITH q AS (SELECT {Q_} AS g)
        SELECT pb.id, ST_Area(ST_CollectionExtract(ST_Intersection(pb.footprint, q.g), 3)::geography)/1e6 AS ov
        FROM catalog_phienbannguon pb, q WHERE pb.id = ANY(%s) AND ST_Intersects(pb.footprint, q.g)""", [gj, ids])}
    cov = fetch_all(f"""
        WITH q AS (SELECT {Q_} AS g),
        vs AS (SELECT pb.footprint f, n.vai_tro FROM catalog_phienbannguon pb
               JOIN catalog_nguondulieu n ON n.id = pb.nguon_id, q
               WHERE pb.id = ANY(%s) AND ST_Intersects(pb.footprint, q.g)),
        m AS (SELECT ST_UnaryUnion(ST_Collect(f)) g FROM vs WHERE vai_tro = 'DO_TRUC_TIEP'),
        k AS (SELECT ST_UnaryUnion(ST_Collect(f)) g FROM vs WHERE vai_tro = 'KHAI_BAO'),
        t AS (SELECT ST_UnaryUnion(ST_Collect(f)) g FROM vs WHERE vai_tro = 'THAM_CHIEU')
        SELECT
         CASE WHEN m.g IS NULL THEN 0 ELSE ST_Area(ST_CollectionExtract(ST_Intersection(q.g, m.g), 3)::geography)/1e6 END AS do_truc_tiep,
         CASE WHEN k.g IS NULL THEN 0 WHEN m.g IS NULL THEN ST_Area(ST_CollectionExtract(ST_Intersection(q.g, k.g), 3)::geography)/1e6
              ELSE ST_Area(ST_CollectionExtract(ST_Intersection(q.g, ST_Difference(k.g, m.g)), 3)::geography)/1e6 END AS chi_khai_bao,
         CASE WHEN t.g IS NULL THEN 0 WHEN m.g IS NULL THEN ST_Area(ST_CollectionExtract(ST_Intersection(q.g, t.g), 3)::geography)/1e6
              ELSE ST_Area(ST_CollectionExtract(ST_Intersection(q.g, ST_Difference(t.g, m.g)), 3)::geography)/1e6 END AS chi_tham_chieu,
         ST_AsGeoJSON(ST_CollectionExtract(CASE WHEN m.g IS NULL THEN q.g ELSE ST_Difference(q.g, m.g) END, 3)) AS chua_do
        FROM q, m, k, t""", [gj, ids])[0]
    do_tt = min(float(cov["do_truc_tiep"]), area)
    chua = max(area - do_tt, 0.0)
    chua_pct = chua / area * 100 if area else 0.0
    today = dt.date.today()
    rows = []
    for pid, ov in over.items():
        pb = pbs[pid]
        tot, why, age = danh_gia(pb, today)
        dot = pb.nguon.dot
        main = pb.tep.filter(vai="CHINH").first()
        rows.append({
            "phien_ban_id": pid, "nguon_id": pb.nguon_id, "ma": pb.nguon.ma, "ten": pb.nguon.ten, "loai": pb.nguon.loai,
            "vai_tro": pb.nguon.vai_tro, "trang_thai": pb.trang_thai, "so_phien_ban": pb.so_phien_ban,
            "ngay_do": pb.ngay_do, "tuoi_nam": age, "cap_s44": pb.hieu_luc("cap_s44"), "catzoc": pb.catzoc,
            "moc_do_sau": pb.hieu_luc("moc_do_sau"),
            "dot": {"ma": dot.ma, "ten": dot.ten, "tau": dot.tau, "thiet_bi": dot.thiet_bi, "phuong_phap": dot.phuong_phap} if dot else None,
            "tep_chinh": main.duong_dan if main else None, "tep_chinh_id": main.id if main else None,
            "dien_tich_phu_km2": round(ov, 4), "ty_le_vung_ve": round(ov / area * 100, 1) if area else 0.0,
            "du_tot": tot, "ly_do_khong_du_tot": why if pb.nguon.vai_tro == "DO_TRUC_TIEP" else [],
        })
    rows.sort(key=lambda r: (r["ngay_do"] is None, -(r["ngay_do"].toordinal() if r["ngay_do"] else 0), r["ma"]))
    do = [r for r in rows if r["vai_tro"] == "DO_TRUC_TIEP"]
    moi_nhat = do[0] if do else None
    reasons = []
    if not do:
        reasons.append("Khoảng trống khảo sát: chưa có số liệu đo trực tiếp (đã duyệt) trong vùng này.")
    else:
        if chua_pct > settings.UNCOVERED_PCT:
            reasons.append(f"{chua_pct:.0f}% diện tích vùng chưa có số liệu đo trực tiếp.")
        if not any(r["du_tot"] for r in do):
            reasons.append(f"Không có nguồn đo nào vừa mới (≤ {settings.STALE_YEARS:g} năm) vừa đủ tin cậy (mốc độ sâu rõ, đã đánh giá S-44).")
    note = None
    if not do and (cov["chi_tham_chieu"] > 0 or any(r["vai_tro"] == "THAM_CHIEU" for r in rows)):
        note = "Vùng này chỉ có dữ liệu tham chiếu (ENC), chưa có số liệu đo."
    return {
        "dien_tich_km2": round(area, 4),
        "bang_chung": {"da_do_km2": round(do_tt, 4), "chi_khai_bao_km2": round(float(cov["chi_khai_bao"]), 4),
                       "chi_tham_chieu_km2": round(float(cov["chi_tham_chieu"]), 4), "chua_do_km2": round(chua, 4),
                       "chua_do_pct": round(chua_pct, 1)},
        "chua_do": json.loads(cov["chua_do"]) if chua > 1e-9 and cov["chua_do"] else None,
        "nguon": rows,
        "cau_1": {"da_do": bool(do), "moi_nhat": moi_nhat["ngay_do"] if moi_nhat else None,
                  "phuong_phap": moi_nhat["dot"]["phuong_phap"] if moi_nhat and moi_nhat["dot"] else None,
                  "thiet_bi": moi_nhat["dot"]["thiet_bi"] if moi_nhat and moi_nhat["dot"] else None,
                  "phuong_phap_tat_ca": sorted({r["dot"]["phuong_phap"] for r in do if r["dot"]}),
                  "cap_s44_tot_nhat": _best([r["cap_s44"] for r in do], S44_ORDER),
                  "catzoc_tot_nhat": _best([r["catzoc"] for r in rows], ZOC_ORDER), "ghi_chu": note},
        "cau_2": {"so_nguon": len(rows)},
        "cau_3": {"can_khao_sat_lai": bool(reasons), "ly_do": reasons, "nguong_nam": settings.STALE_YEARS,
                  "nguong_chua_do_pct": settings.UNCOVERED_PCT},
    }


def good_ids(user, today=None):
    """(đã duyệt + đo trực tiếp, trong đó 'đủ tốt')"""
    allm, good = [], []
    for pb in visible_versions(user, False).filter(trang_thai=D.DA_DUYET, nguon__vai_tro="DO_TRUC_TIEP").exclude(footprint=None):
        allm.append(pb.id)
        if danh_gia(pb, today)[0]:
            good.append(pb.id)
    return allm, good


def gaps(user):
    aoi = KhuVuc.objects.exclude(ranh=None).count()
    if not aoi:
        raise ValueError("Chưa có khu vực nào được vẽ ranh. Vẽ vùng trên bản đồ rồi gán làm ranh khu vực (quản trị).")
    allm, good = good_ids(user)
    r = fetch_all("""
        WITH aoi AS (SELECT ST_UnaryUnion(ST_Collect(ranh)) g FROM catalog_khuvuc WHERE ranh IS NOT NULL),
        m AS (SELECT ST_UnaryUnion(ST_Collect(footprint)) g FROM catalog_phienbannguon WHERE id = ANY(%s)),
        f AS (SELECT ST_UnaryUnion(ST_Collect(footprint)) g FROM catalog_phienbannguon WHERE id = ANY(%s)),
        x AS (SELECT aoi.g AS a,
               CASE WHEN m.g IS NULL THEN aoi.g ELSE ST_Difference(aoi.g, m.g) END AS trong,
               CASE WHEN m.g IS NULL THEN NULL WHEN f.g IS NULL THEN ST_Intersection(aoi.g, m.g)
                    ELSE ST_Difference(ST_Intersection(aoi.g, m.g), f.g) END AS cu
              FROM aoi, m, f)
        SELECT ST_Area(a::geography)/1e6 AS aoi_km2,
               COALESCE(ST_Area(ST_CollectionExtract(trong, 3)::geography)/1e6, 0) AS trong_km2,
               COALESCE(ST_Area(ST_CollectionExtract(cu, 3)::geography)/1e6, 0) AS cu_km2,
               ST_AsGeoJSON(ST_CollectionExtract(trong, 3)) AS trong, ST_AsGeoJSON(ST_CollectionExtract(cu, 3)) AS cu
        FROM x""", [allm, good])[0]
    return {"nguong_nam": settings.STALE_YEARS, "aoi_km2": round(float(r["aoi_km2"]), 2), "trong_km2": round(float(r["trong_km2"]), 2),
            "cu_km2": round(float(r["cu_km2"]), 2), "trong": json.loads(r["trong"]) if r["trong"] else None,
            "cu": json.loads(r["cu"]) if r["cu"] else None}
