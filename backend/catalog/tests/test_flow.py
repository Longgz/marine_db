"""Kiểm thử luồng nghiệp vụ end-to-end bằng gói mẫu thật (samples/GOI_MAU_S2025_03.zip)."""
import io
import shutil
import tempfile
import zipfile
from pathlib import Path

import openpyxl
from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from catalog import domains as D
from catalog.ingest import readers as R
from catalog.ingest.package import PackageError, safe_extract
from catalog.ingest.pipeline import check_import
from catalog.models import DuAn, KhuVuc, LanNhap, NguonDuLieu, PhienBanNguon

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "samples" / "GOI_MAU_S2025_03.zip"
TMP = tempfile.mkdtemp()


def poly(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


@override_settings(STAGING_ROOT=Path(TMP) / "staging", STORE_ROOT=Path(TMP) / "store")
class FlowTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        mk = lambda n, r: User.objects.create_user(n, password="x", role=r)
        cls.admin, cls.reviewer, cls.editor, cls.viewer = mk("a", D.ADMIN), mk("r", D.REVIEWER), mk("e", D.EDITOR), mk("v", D.VIEWER)

    def api(self, user):
        c = APIClient(); c.force_authenticate(user); return c

    def upload(self, user, path=SAMPLE):
        c = self.api(user)
        r = c.post("/api/lan-nhap/", {"file": SimpleUploadedFile(Path(path).name, Path(path).read_bytes())}, format="multipart")
        self.assertEqual(r.status_code, 201, r.content)
        call_command("process_imports", "--once")
        return c, r.json()["id"], c.get(f"/api/lan-nhap/{r.json()['id']}/").json()

    # ---- mẫu Excel
    def test_template_headers_match_domains(self):
        wb = openpyxl.load_workbook(ROOT / "backend/assets/metadata_mau_chuan.xlsx")
        for sheet, cols in (("DOT_KHAO_SAT", D.COT_DOT), ("NGUON_DU_LIEU", D.COT_NGUON), ("DU_AN", D.COT_DU_AN), ("KHU_VUC", D.COT_KHU_VUC)):
            self.assertEqual([c.value for c in wb[sheet][1]][:len(cols)], cols)

    # ---- an toàn gói
    def test_zip_security(self):
        for name, files, msg in [("slip", {"../x.txt": b"1"}, "không an toàn"), ("abs", {"/etc/x": b"1"}, "không an toàn"),
                                 ("nested", {"a.zip": b"1"}, "lồng"), ("win", {"C:/x.txt": b"1"}, "không an toàn")]:
            p = Path(TMP) / f"{name}.zip"
            with zipfile.ZipFile(p, "w") as z:
                for k, v in files.items(): z.writestr(k, v)
            with self.assertRaisesRegex(PackageError, msg):
                safe_extract(p, Path(TMP) / f"out_{name}")
        self.assertFalse((Path(TMP) / "x.txt").exists())

    def test_bad_zip_is_reported_not_crash(self):
        c = self.api(self.editor)
        r = c.post("/api/lan-nhap/", {"file": SimpleUploadedFile("hong.zip", b"khong phai zip")}, format="multipart")
        call_command("process_imports", "--once")
        out = c.get(f"/api/lan-nhap/{r.json()['id']}/").json()
        self.assertTrue(out["tong"]["co_loi_chan"])
        self.assertEqual(out["ket_qua"]["loi_goi"][0]["ma_kt"], "GOI-KHONG-HOP-LE")

    # ---- readers: đường lỗi
    def test_reader_error_paths(self):
        d = Path(TMP) / "tin"; d.mkdir(exist_ok=True)
        with self.assertRaisesRegex(R.ReadError, "ESRI TIN"):
            R.read_tin(d, None, None)
        for n in ("tnod.adf", "tnxy.adf", "tnz.adf"): (d / n).write_bytes(b"x")
        with self.assertRaisesRegex(R.ReadError, "hull"):
            R.read_tin(d, None, None)
        bad = Path(TMP) / "x.000"; bad.write_bytes(b"khong phai S57")
        with self.assertRaises(R.ReadError):
            R.read_enc(bad)

    def test_xyz_sign_warning_and_swap_error(self):
        s = R.srs_from_code("EPSG:4326")
        p = Path(TMP) / "neg.xyz"
        p.write_text("\n".join(f"107.00{i} 10.00{i} -{10+i}" for i in range(9)))
        r = R.read_xyz(p, s, "SAU_DUONG")
        self.assertTrue(any("nhầm dấu Z" in w for w in r["canh_bao"]))
        swapped = Path(TMP) / "swap.xyz"; swapped.write_text("\n".join(f"10.00{i} 107.00{i} 5" for i in range(9)))   # cột Y = 107 > 90
        with self.assertRaisesRegex(R.ReadError, "đảo cột X/Y"):
            R.read_xyz(swapped, s, "SAU_DUONG")
        ok = Path(TMP) / "ok.xyz"; ok.write_text("\n".join(f"107.00{i} 10.00{i} 5" for i in range(9)))
        self.assertEqual(R.read_xyz(ok, s, "SAU_DUONG")["so_doi_tuong"], 9)

    # ---- luồng chính
    def test_full_flow(self):
        # 1) chuyên viên: bị chặn vì dự án / khu vực chưa có (chỉ quản trị tạo)
        _, _, rep = self.upload(self.editor)
        self.assertTrue(rep["tong"]["co_loi_chan"])
        codes = {i["ma_kt"] for d in rep["ket_qua"]["dot"] for i in d["loi"]}
        self.assertEqual(codes, {"FK-DU-AN", "FK-KHU-VUC"})
        c_ed = self.api(self.editor)
        self.assertEqual(c_ed.post(f"/api/lan-nhap/{rep['id']}/luu_nhap/").status_code, 400)   # không lưu được khi còn lỗi

        # 2) quản trị: gói sạch → lưu nháp
        ca, lan_id, rep = self.upload(self.admin)
        self.assertEqual((rep["tong"]["loi"], rep["tong"]["canh_bao"], rep["tong"]["nguon"]), (0, 0, 8))
        with self.captureOnCommitCallbacks(execute=True):   # dọn vùng tạm chạy ở on_commit
            r = ca.post(f"/api/lan-nhap/{lan_id}/luu_nhap/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((DuAn.objects.count(), KhuVuc.objects.count(), PhienBanNguon.objects.count()), (2, 2, 8))
        self.assertTrue(all(p.trang_thai == D.NHAP for p in PhienBanNguon.objects.all()))
        self.assertFalse((Path(TMP) / "staging" / str(lan_id)).exists(), "vùng tạm phải được dọn")
        self.assertEqual(ca.post(f"/api/lan-nhap/{lan_id}/luu_nhap/").status_code, 400)       # không lưu hai lần

        # 3) người xem chưa thấy gì (chỉ nguồn đã duyệt)
        self.assertEqual(self.api(self.viewer).get("/api/nguon/").json()["count"], 0)

        # 4) quy trình: gửi duyệt → người nhập không tự duyệt → KSCL duyệt
        pbs = list(PhienBanNguon.objects.select_related("nguon"))
        for pb in pbs:
            self.assertEqual(ca.post(f"/api/phien-ban/{pb.id}/gui-duyet/").status_code, 200, pb.nguon.ma)
        pb0 = pbs[0]
        self.assertEqual(ca.post(f"/api/phien-ban/{pb0.id}/duyet/").status_code, 400)           # admin = người nhập
        self.assertEqual(self.api(self.editor).post(f"/api/phien-ban/{pb0.id}/duyet/").status_code, 404)   # chuyên viên khác không thấy bản chờ duyệt của người khác
        cr = self.api(self.reviewer)
        self.assertEqual(cr.post(f"/api/phien-ban/{pb0.id}/tu-choi/", {"ly_do": ""}).status_code, 400)  # từ chối phải có lý do
        for pb in pbs:
            self.assertEqual(cr.post(f"/api/phien-ban/{pb.id}/duyet/").status_code, 200, pb.nguon.ma)
        cv = self.api(self.viewer)
        self.assertEqual(cv.get("/api/nguon/").json()["count"], 8)
        self.assertEqual(len(cv.get("/api/ban-do/footprints/").json()["features"]), 8)

        # 5) tra cứu vùng
        q = lambda *b, **k: cv.post("/api/tra-cuu/vung/", {"geometry": poly(*b), **k}, format="json").json()
        r1 = q(107.006, 10.003, 107.014, 10.012)               # trong vùng đo 2025
        self.assertTrue(r1["cau_1"]["da_do"]); self.assertGreater(r1["bang_chung"]["da_do_km2"] / r1["dien_tich_km2"], 0.99)
        self.assertFalse(r1["cau_3"]["can_khao_sat_lai"], r1["cau_3"])
        self.assertEqual(str(r1["cau_1"]["moi_nhat"]), "2025-09-20")      # nguồn đo mới nhất: đợt SBES kiểm tra chéo
        self.assertEqual(r1["cau_1"]["phuong_phap"], "SBES")
        self.assertEqual(r1["cau_1"]["phuong_phap_tat_ca"], ["MBES", "SBES"])
        self.assertTrue(all(n["ngay_do"] for n in r1["nguon"]))
        self.assertGreaterEqual(r1["nguon"][0]["ngay_do"], r1["nguon"][-1]["ngay_do"])           # mới nhất trước
        r2 = q(107.1, 10.1, 107.11, 10.11)                       # ngoài mọi nguồn
        self.assertFalse(r2["cau_1"]["da_do"]); self.assertTrue(r2["cau_3"]["can_khao_sat_lai"])
        self.assertIn("Khoảng trống", r2["cau_3"]["ly_do"][0])
        r3 = q(107.0005, 10.002, 107.003, 10.008)                # chỉ có tư liệu 1997
        self.assertTrue(r3["cau_1"]["da_do"]); self.assertTrue(r3["cau_3"]["can_khao_sat_lai"])
        self.assertTrue(any("cũ" in x for n in r3["nguon"] for x in n["ly_do_khong_du_tot"]))
        r4 = q(107.014, 10.005, 107.03, 10.02)                   # phủ một phần
        self.assertGreater(r4["bang_chung"]["chua_do_pct"], 5); self.assertTrue(r4["cau_3"]["can_khao_sat_lai"])
        self.assertIsNotNone(r4["chua_do"])
        # vùng chỉ trùng DOI_TUONG / KHAI_BAO không được tính là đã đo: footprint vùng CATZOC phủ cả khối
        self.assertTrue(any(n["vai_tro"] == "DOI_TUONG" for n in r1["nguon"]))
        self.assertLessEqual(r1["bang_chung"]["da_do_km2"], r1["dien_tich_km2"] + 1e-6)

        # 6) khoảng trống toàn khu vực
        ca.patch(f"/api/khu-vuc/{KhuVuc.objects.first().id}/", {"ranh": poly(106.995, 9.995, 107.03, 10.02)}, format="json")
        g = cv.get("/api/tra-cuu/khoang-trong/").json()
        self.assertGreater(g["trong_km2"], 0); self.assertGreater(g["cu_km2"], 0); self.assertLess(g["trong_km2"], g["aoi_km2"])
        kpi = cv.get("/api/tong-quan/").json()
        self.assertEqual(kpi["nguon_da_duyet"], 8); self.assertGreater(kpi["dien_tich_da_do_km2"], 0)

        # 7) phiên bản mới của cùng ma_nguon (admin): v2 NHÁP, v1 vẫn đã duyệt đến khi v2 được duyệt
        _, lan2, rep2 = self.upload(self.admin)
        self.assertEqual(rep2["tong"]["co_loi_chan"], False)
        self.assertEqual({n["phien_ban_moi"] for n in rep2["ket_qua"]["nguon"]}, {2})
        self.assertFalse(any(i["ma_kt"] == "TRUNG-NOI-DUNG" for n in rep2["ket_qua"]["nguon"] for i in n["canh_bao"]))   # cùng ma_nguon: không báo trùng
        ca.post(f"/api/lan-nhap/{lan2}/luu_nhap/")
        v2 = PhienBanNguon.objects.get(nguon__ma="NG-2025-001", so_phien_ban=2)
        self.assertEqual(PhienBanNguon.objects.get(nguon__ma="NG-2025-001", so_phien_ban=1).trang_thai, D.DA_DUYET)
        ca.post(f"/api/phien-ban/{v2.id}/gui-duyet/"); self.assertEqual(cr.post(f"/api/phien-ban/{v2.id}/duyet/").status_code, 200)
        self.assertEqual(PhienBanNguon.objects.get(nguon__ma="NG-2025-001", so_phien_ban=1).trang_thai, D.THAY_THE)
        # chuyên viên khác không được nộp phiên bản mới cho nguồn của người khác
        _, _, rep3 = self.upload(self.editor)
        self.assertTrue(any(i["ma_kt"] == "NGUON-CUA-NGUOI-KHAC" for n in rep3["ket_qua"]["nguon"] for i in n["loi"]))

        # 8) tải tệp gốc, xuất danh mục, nhật ký
        pb = PhienBanNguon.objects.get(nguon__ma="NG-2025-001", so_phien_ban=2); tep = pb.tep.first()
        resp = cv.get(f"/api/tep/{tep.id}/download/"); self.assertEqual(resp.status_code, 200)
        self.assertEqual(b"".join(resp.streaming_content), (Path(TMP) / "store" / tep.luu_tru).read_bytes())
        self.assertTrue(cv.get("/api/nguon/export/?dinh_dang=csv").content.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(len(cv.get("/api/nguon/export/").json()["features"]), 8)
        self.assertEqual(cv.get("/api/nhat-ky/").status_code, 403)
        self.assertGreater(cr.get("/api/nhat-ky/").json()["count"], 20)

    def test_clean_staging(self):
        from datetime import timedelta
        from django.utils import timezone
        old = LanNhap.objects.create(ten_goi="cu.zip", nguoi_nhap=self.editor, trang_thai=LanNhap.CHECKED)
        new = LanNhap.objects.create(ten_goi="moi.zip", nguoi_nhap=self.editor, trang_thai=LanNhap.CHECKED)
        LanNhap.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=30))
        stg = Path(TMP) / "staging"
        for i in (old.id, new.id, 99999): (stg / str(i)).mkdir(parents=True, exist_ok=True)
        call_command("clean_staging", "--days", "7")
        self.assertFalse((stg / str(old.id)).exists()); self.assertFalse((stg / "99999").exists())   # cũ + mồ côi bị xóa
        self.assertTrue((stg / str(new.id)).exists())                                                  # gói mới giữ lại
        old.refresh_from_db(); self.assertEqual(old.trang_thai, LanNhap.DISCARDED)

    def test_permissions(self):
        self.assertEqual(self.api(self.viewer).post("/api/lan-nhap/", {"file": SimpleUploadedFile("a.zip", b"x")}, format="multipart").status_code, 403)
        self.assertEqual(self.api(self.editor).post("/api/du-an/", {"ma": "X", "ten": "x", "don_vi_chu_tri": "y"}, format="json").status_code, 403)
        self.assertEqual(self.api(self.admin).post("/api/du-an/", {"ma": "X", "ten": "x", "don_vi_chu_tri": "y"}, format="json").status_code, 201)
        self.assertEqual(APIClient().get("/api/nguon/").status_code, 401)
