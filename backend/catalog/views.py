import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.db.models import ProtectedError
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import AdminWriteElseRead, EditorWriteElseRead, IsEditor, IsReviewer
from . import domains as D
from .ingest.pipeline import CommitError, commit_import, discard_import, staging_dir
from .models import DotKhaoSat, DuAn, KhuVuc, LanNhap, NguonDuLieu, NhatKy, PhienBanNguon, Tep
from .serializers import DotSerializer, DuAnSerializer, KhuVucSerializer
from .services import query as Q
from .services import workflow as W
from .services.audit import log


class Page(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 500


def uname(u):
    return (u.get_full_name() or u.username) if u else None


# ------------------------------------------------------------------ danh mục
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def danh_muc(request):
    return Response({
        "lists": {k: [{"ma": c, "mo_ta": d} for c, d in v] for k, v in D.LISTS.items()},
        "trang_thai": [{"ma": c, "mo_ta": d} for c, d in D.TRANG_THAI],
        "cau_hinh": {"stale_years": settings.STALE_YEARS, "uncovered_pct": settings.UNCOVERED_PCT,
                     "max_zip_bytes": settings.MAX_ZIP_BYTES},
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def mau_excel(request):
    return FileResponse(open(settings.TEMPLATE_FILE, "rb"), as_attachment=True, filename="metadata_mau_chuan.xlsx")


class DuAnViewSet(viewsets.ModelViewSet):
    queryset = DuAn.objects.all()
    serializer_class = DuAnSerializer
    permission_classes = [AdminWriteElseRead]
    pagination_class = None

    def destroy(self, request, *a, **k):
        try:
            return super().destroy(request, *a, **k)
        except ProtectedError:
            return Response({"detail": "Dự án đang có đợt khảo sát, không xóa được."}, status=409)


class KhuVucViewSet(DuAnViewSet):
    queryset = KhuVuc.objects.all()
    serializer_class = KhuVucSerializer


class DotViewSet(viewsets.ModelViewSet):
    queryset = DotKhaoSat.objects.select_related("du_an", "khu_vuc")
    serializer_class = DotSerializer
    permission_classes = [EditorWriteElseRead]
    pagination_class = None

    def _own(self, obj, user):
        if not (user.is_admin_role or obj.tao_boi_id == user.id):
            raise ValidationError("Chỉ người tạo đợt (hoặc quản trị) mới sửa / xóa.")

    def perform_create(self, ser):
        o = ser.save(tao_boi=self.request.user)
        log(self.request.user, "DotKhaoSat", o.id, "TAO")

    def perform_update(self, ser):
        self._own(ser.instance, self.request.user)
        o = ser.save()
        log(self.request.user, "DotKhaoSat", o.id, "SUA")

    def destroy(self, request, *a, **k):
        obj = self.get_object()
        self._own(obj, request.user)
        try:
            obj.delete()
        except ProtectedError:
            return Response({"detail": "Đợt đang có nguồn dữ liệu, không xóa được."}, status=409)
        log(request.user, "DotKhaoSat", obj.id, "XOA", ma=obj.ma)
        return Response(status=204)


# ------------------------------------------------------------------ nguồn
def row(pb):
    ng, dot = pb.nguon, pb.nguon.dot
    tot, _why, age = W.danh_gia(pb)
    return {"id": ng.id, "phien_ban_id": pb.id, "ma": ng.ma, "ten": ng.ten, "loai": ng.loai, "vai_tro": ng.vai_tro,
            "trang_thai": pb.trang_thai, "so_phien_ban": pb.so_phien_ban, "ngay_do": pb.ngay_do, "tuoi_nam": age,
            "dot": {"id": dot.id, "ma": dot.ma, "ten": dot.ten} if dot else None,
            "cap_s44": pb.hieu_luc("cap_s44"), "catzoc": pb.catzoc, "moc_do_sau": pb.hieu_luc("moc_do_sau"),
            "so_doi_tuong": pb.so_doi_tuong, "z_min": pb.z_min, "z_max": pb.z_max, "crs": pb.crs_doc,
            "thieu": W.blockers(pb) if pb.trang_thai == D.NHAP else [], "du_tot": tot,
            "ly_do": pb.ly_do if pb.trang_thai == D.NHAP else ""}


def filtered(request):
    p, user = request.query_params, request.user
    pbs = list(Q.visible_versions(user).filter(trang_thai=p["trang_thai"])) if p.get("trang_thai") else Q.displayed_versions(user)
    q = (p.get("q") or "").lower()
    out = []
    for pb in pbs:
        ng = pb.nguon
        if q and q not in ng.ten.lower() and q not in ng.ma.lower():
            continue
        if p.get("loai") and ng.loai != p["loai"]:
            continue
        if p.get("vai_tro") and ng.vai_tro != p["vai_tro"]:
            continue
        if p.get("dot") and (not ng.dot or ng.dot.ma != p["dot"]):
            continue
        if p.get("du_an") and (not ng.dot or ng.dot.du_an.ma != p["du_an"]):
            continue
        if p.get("nam") and (not pb.ngay_do or str(pb.ngay_do.year) != p["nam"]):
            continue
        if p.get("thieu") == "1" and not (pb.trang_thai == D.NHAP and W.blockers(pb)):
            continue
        out.append(pb)
    out.sort(key=lambda pb: (pb.ngay_do is None, -(pb.ngay_do.toordinal() if pb.ngay_do else 0), pb.nguon.ma))
    return out


def version_detail(pb, user):
    ng = pb.nguon
    d = row(pb)
    d.update({
        "ghi_chu": pb.ghi_chu, "epsg_nguon": pb.epsg_nguon, "quy_uoc_z": pb.quy_uoc_z, "moc_do_sau_ghi_de": pb.moc_do_sau,
        "cap_s44_ghi_de": pb.cap_s44, "bbox": list(pb.footprint.extent) if pb.footprint else None,
        "thong_ke": pb.thong_ke, "nguoi_nhap": uname(pb.nguoi_nhap), "nguoi_duyet": uname(pb.nguoi_duyet), "duyet_luc": pb.duyet_luc,
        "created_at": pb.created_at, "lan_nhap_id": pb.lan_nhap_id,
        "tep": [{"id": t.id, "duong_dan": t.duong_dan, "vai": t.vai, "kich_thuoc": t.kich_thuoc, "sha256": t.sha256} for t in pb.tep.all()],
        "thieu": W.blockers(pb) if pb.trang_thai in (D.NHAP, D.CHO_DUYET) else [],
        "ly_do_khong_du_tot": W.danh_gia(pb)[1] if ng.vai_tro == "DO_TRUC_TIEP" else [],
        "quyen": {"sua": W.can_edit(pb, user), "gui_duyet": W.can_edit(pb, user),
                  "duyet": user.is_reviewer and pb.trang_thai == D.CHO_DUYET and pb.nguoi_nhap_id != user.id,
                  "tu_choi": user.is_reviewer and pb.trang_thai == D.CHO_DUYET,
                  "luu_tru": user.is_admin_role and pb.trang_thai in (D.DA_DUYET, D.THAY_THE), "xoa": W.can_edit(pb, user)},
    })
    return d


class NguonViewSet(viewsets.ViewSet):
    def list(self, request):
        pg = Page()
        page = pg.paginate_queryset([row(pb) for pb in filtered(request)], request)
        return pg.get_paginated_response(page)

    def retrieve(self, request, pk=None):
        ng = get_object_or_404(NguonDuLieu.objects.select_related("dot__du_an", "dot__khu_vuc"), pk=pk)
        vers = list(Q.visible_versions(request.user).filter(nguon=ng).order_by("-so_phien_ban"))
        if not vers:
            raise NotFound()
        dot = ng.dot
        out = {"id": ng.id, "ma": ng.ma, "ten": ng.ten, "loai": ng.loai, "vai_tro": ng.vai_tro,
               "dot": None if not dot else {"id": dot.id, "ma": dot.ma, "ten": dot.ten, "du_an": dot.du_an.ten, "khu_vuc": dot.khu_vuc.ten,
                                            "tau": dot.tau, "thiet_bi": dot.thiet_bi, "phuong_phap": dot.phuong_phap,
                                            "ngay_bat_dau": dot.ngay_bat_dau, "ngay_ket_thuc": dot.ngay_ket_thuc,
                                            "don_vi_thuc_hien": dot.don_vi_thuc_hien, "he_toa_do": dot.he_toa_do,
                                            "moc_do_sau": dot.moc_do_sau, "cap_s44": dot.cap_s44},
               "nguon_goc": [{"id": x.id, "ma": x.ma, "ten": x.ten, "loai": x.loai} for x in ng.nguon_goc.all()],
               "dan_xuat": [{"id": x.id, "ma": x.ma, "ten": x.ten, "loai": x.loai} for x in ng.dan_xuat.all()],
               "phien_ban": [version_detail(pb, request.user) for pb in vers]}
        if request.user.sees_all:
            out["nhat_ky"] = [{"thoi_gian": n.thoi_gian, "nguoi": uname(n.user), "hanh_dong": n.hanh_dong, "chi_tiet": n.chi_tiet}
                              for n in NhatKy.objects.filter(doi_tuong="PhienBanNguon", doi_tuong_id__in=[str(v.id) for v in vers])[:40]]
        return Response(out)

    @action(detail=False, url_path="export")
    def export(self, request):
        pbs = filtered(request)
        fmt = request.query_params.get("dinh_dang", "geojson")
        log(request.user, "NguonDuLieu", "-", "XUAT", dinh_dang=fmt, so_nguon=len(pbs))
        if fmt == "csv":
            resp = HttpResponse(content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="danh-muc-nguon.csv"'
            resp.write("\ufeff")
            w = csv.writer(resp)
            cols = ["ma", "ten", "loai", "vai_tro", "trang_thai", "ngay_do", "dot", "cap_s44", "catzoc", "moc_do_sau", "so_doi_tuong", "crs"]
            w.writerow(cols)
            for pb in pbs:
                r = row(pb); r["dot"] = r["dot"]["ma"] if r["dot"] else ""
                w.writerow([r[c] if r[c] is not None else "" for c in cols])
            return resp
        feats = [{"type": "Feature", "geometry": json.loads(pb.footprint.geojson) if pb.footprint else None,
                  "properties": {k: v for k, v in row(pb).items() if k in ("ma", "ten", "loai", "vai_tro", "trang_thai", "ngay_do", "cap_s44", "catzoc", "moc_do_sau", "so_doi_tuong", "crs")}
                  | {"dot": pb.nguon.dot.ma if pb.nguon.dot else None}} for pb in pbs]
        resp = JsonResponse({"type": "FeatureCollection", "features": feats}, json_dumps_params={"ensure_ascii": False})
        resp["Content-Disposition"] = 'attachment; filename="danh-muc-nguon.geojson"'
        return resp


class PhienBanViewSet(viewsets.GenericViewSet):
    queryset = PhienBanNguon.objects.all()

    def get_queryset(self):
        return Q.visible_versions(self.request.user)

    def retrieve(self, request, pk=None):
        return Response(version_detail(self.get_object(), request.user))

    def partial_update(self, request, pk=None):
        pb = self.get_object()
        try:
            W.update_metadata(pb, request.user, request.data)
        except W.WorkflowError as e:
            raise ValidationError(str(e))
        pb.refresh_from_db()
        return Response(version_detail(pb, request.user))

    def destroy(self, request, pk=None):
        try:
            W.delete_draft(self.get_object(), request.user)
        except W.WorkflowError as e:
            raise ValidationError(str(e))
        return Response(status=204)

    def _act(self, request, fn, *args):
        pb = self.get_object()
        try:
            fn(pb, request.user, *args)
        except W.WorkflowError as e:
            raise ValidationError(str(e))
        pb.refresh_from_db()
        return Response(version_detail(pb, request.user))

    @action(detail=True, methods=["post"], url_path="gui-duyet")
    def gui_duyet(self, request, pk=None): return self._act(request, W.submit)

    @action(detail=True, methods=["post"])
    def duyet(self, request, pk=None): return self._act(request, W.approve)

    @action(detail=True, methods=["post"], url_path="tu-choi")
    def tu_choi(self, request, pk=None): return self._act(request, W.reject, request.data.get("ly_do", ""))

    @action(detail=True, methods=["post"], url_path="luu-tru")
    def luu_tru(self, request, pk=None): return self._act(request, W.archive, request.data.get("ly_do", ""))


class TepDownload(APIView):
    def get(self, request, pk):
        t = get_object_or_404(Tep, pk=pk)
        if not Q.visible_versions(request.user).filter(pk=t.phien_ban_id).exists():
            raise NotFound()
        path = Path(settings.STORE_ROOT) / t.luu_tru
        if not path.exists():
            raise NotFound("Tệp không còn trong kho.")
        log(request.user, "Tep", t.id, "TAI_XUONG", duong_dan=t.duong_dan)
        return FileResponse(open(path, "rb"), as_attachment=True, filename=Path(t.duong_dan).name)


# ------------------------------------------------------------------ bản đồ & tra cứu
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def footprints(request):
    feats = []
    for pb in Q.displayed_versions(request.user):
        if not pb.footprint:
            continue
        r = row(pb)
        feats.append({"type": "Feature", "geometry": json.loads(pb.footprint.geojson),
                      "properties": {k: r[k] for k in ("id", "phien_ban_id", "ma", "ten", "loai", "vai_tro", "trang_thai", "ngay_do",
                                                       "tuoi_nam", "cap_s44", "catzoc", "du_tot")}})
    return Response({"type": "FeatureCollection", "features": feats})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def tra_cuu_vung(request):
    try:
        res = Q.run_query(request.data.get("geometry"), request.user, bool(request.data.get("gom_nhap")))
    except (ValueError, TypeError) as e:
        raise ValidationError(str(e) or "Vùng vẽ không hợp lệ.")
    return Response(res)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def khoang_trong(request):
    try:
        return Response(Q.gaps(request.user))
    except ValueError as e:
        raise ValidationError(str(e))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def tong_quan(request):
    u = request.user
    vis = list(Q.visible_versions(u))
    approved = [p for p in vis if p.trang_thai == D.DA_DUYET]
    measured = [p for p in approved if p.nguon.vai_tro == "DO_TRUC_TIEP"]
    allm, good = Q.good_ids(u)
    km2 = 0.0
    if allm:
        km2 = float(Q.fetch_all("SELECT ST_Area(ST_UnaryUnion(ST_Collect(footprint))::geography)/1e6 AS a FROM catalog_phienbannguon WHERE id = ANY(%s)", [allm])[0]["a"] or 0)
    stale = sum(1 for p in measured if (W.tuoi_nam(p.ngay_do) or 99) > settings.STALE_YEARS)
    try:
        g = Q.gaps(u)
        cover = round(100 - g["trong_km2"] / g["aoi_km2"] * 100, 1) if g["aoi_km2"] else None
    except ValueError:
        g, cover = None, None
    thieu = [p for p in vis if p.trang_thai == D.NHAP and W.blockers(p) and (u.sees_all or p.nguoi_nhap_id == u.id)]
    cho = [p for p in vis if p.trang_thai == D.CHO_DUYET and u.is_reviewer and p.nguoi_nhap_id != u.id]
    todo = [{"loai": "CHO_DUYET", "phien_ban_id": p.id, "nguon_id": p.nguon_id, "ma": p.nguon.ma, "ten": p.nguon.ten} for p in cho] + \
           [{"loai": "THIEU_METADATA", "phien_ban_id": p.id, "nguon_id": p.nguon_id, "ma": p.nguon.ma, "ten": p.nguon.ten, "thieu": W.blockers(p)} for p in thieu]
    return Response({
        "nguon_da_duyet": len({p.nguon_id for p in approved}), "cho_duyet": sum(1 for p in vis if p.trang_thai == D.CHO_DUYET),
        "nhap": sum(1 for p in vis if p.trang_thai == D.NHAP), "thieu_metadata": len(thieu), "nguon_cu": stale,
        "dien_tich_da_do_km2": round(km2, 2), "khu_vuc_co_du_lieu_pct": cover, "khoang_trong": g and {"aoi_km2": g["aoi_km2"], "trong_km2": g["trong_km2"], "cu_km2": g["cu_km2"]},
        "theo_nam": sorted(Counter(p.ngay_do.year for p in approved if p.ngay_do).items()),
        "theo_loai": Counter(p.nguon.loai for p in approved), "theo_cap_s44": Counter(p.hieu_luc("cap_s44") or "CHUA_DG" for p in measured),
        "viec_can_xu_ly": todo[:30], "nguong_nam": settings.STALE_YEARS,
    })


@api_view(["GET"])
@permission_classes([IsReviewer])
def nhat_ky(request):
    qs = NhatKy.objects.select_related("user")
    if request.query_params.get("doi_tuong"):
        qs = qs.filter(doi_tuong=request.query_params["doi_tuong"])
    pg = Page()
    page = pg.paginate_queryset(qs, request)
    return pg.get_paginated_response([{"id": n.id, "thoi_gian": n.thoi_gian, "nguoi": uname(n.user), "doi_tuong": n.doi_tuong,
                                       "doi_tuong_id": n.doi_tuong_id, "hanh_dong": n.hanh_dong, "chi_tiet": n.chi_tiet} for n in page])


# ------------------------------------------------------------------ nhập dữ liệu
def lan_json(l, full=False):
    d = {"id": l.id, "ten_goi": l.ten_goi, "trang_thai": l.trang_thai, "nguoi_nhap": uname(l.nguoi_nhap), "created_at": l.created_at,
         "kich_thuoc": l.kich_thuoc, "tong": (l.ket_qua or {}).get("tong"), "loi_he_thong": l.loi_he_thong}
    if full:
        d["ket_qua"] = l.ket_qua
    return d


class LanNhapViewSet(viewsets.ViewSet):
    permission_classes = [IsEditor]

    def _qs(self, request):
        qs = LanNhap.objects.select_related("nguoi_nhap")
        return qs if request.user.is_admin_role else qs.filter(nguoi_nhap=request.user)

    def list(self, request):
        pg = Page()
        page = pg.paginate_queryset(self._qs(request).exclude(trang_thai=LanNhap.DISCARDED), request)
        return pg.get_paginated_response([lan_json(l) for l in page])

    def create(self, request):
        f = request.FILES.get("file")
        if not f:
            raise ValidationError("Chưa chọn tệp ZIP.")
        if not f.name.lower().endswith(".zip"):
            raise ValidationError("Chỉ nhận tệp .zip.")
        if f.size > settings.MAX_ZIP_BYTES:
            raise ValidationError(f"Gói vượt giới hạn {settings.MAX_ZIP_BYTES / 1024**3:g} GiB.")
        lan = LanNhap.objects.create(ten_goi=f.name[:250], nguoi_nhap=request.user, kich_thuoc=f.size)
        st = staging_dir(lan.id)
        st.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        with open(st / "package.zip", "wb") as out:
            for chunk in f.chunks():
                h.update(chunk); out.write(chunk)
        lan.sha256_goi = h.hexdigest()
        lan.save(update_fields=["sha256_goi"])
        log(request.user, "LanNhap", lan.id, "TAI_GOI", ten=f.name, kich_thuoc=f.size)
        return Response(lan_json(lan), status=201)

    def retrieve(self, request, pk=None):
        return Response(lan_json(get_object_or_404(self._qs(request), pk=pk), full=True))

    @action(detail=True, methods=["post"])
    def luu_nhap(self, request, pk=None):
        lan = get_object_or_404(self._qs(request), pk=pk)
        try:
            created = commit_import(lan.id, request.user)
        except CommitError as e:
            raise ValidationError(str(e))
        return Response({"da_tao": created})

    @action(detail=True, methods=["post"])
    def huy(self, request, pk=None):
        lan = get_object_or_404(self._qs(request), pk=pk)
        if lan.trang_thai == LanNhap.COMMITTED:
            raise ValidationError("Lần nhập đã lưu nháp, không hủy được.")
        discard_import(lan, request.user)
        return Response({"ok": True})
