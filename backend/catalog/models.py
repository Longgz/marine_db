from django.conf import settings
from django.contrib.gis.db import models
from . import domains as D


class DuAn(models.Model):
    ma = models.CharField(max_length=40, unique=True)
    ten = models.CharField(max_length=250)
    don_vi_chu_tri = models.CharField(max_length=200)
    nam = models.PositiveSmallIntegerField(null=True, blank=True)
    ghi_chu = models.TextField(blank=True)
    class Meta: ordering = ["ma"]
    def __str__(self): return f"{self.ma} - {self.ten}"


class KhuVuc(models.Model):
    ma = models.CharField(max_length=40, unique=True)
    ten = models.CharField(max_length=250)
    vung_bien = models.CharField(max_length=200, blank=True)
    ghi_chu = models.TextField(blank=True)
    ranh = models.MultiPolygonField(srid=4326, null=True, blank=True)  # vẽ trên bản đồ
    class Meta: ordering = ["ma"]
    def __str__(self): return f"{self.ma} - {self.ten}"


class DotKhaoSat(models.Model):
    """Xương sống: một đợt đo."""
    ma = models.CharField(max_length=40, unique=True)
    ten = models.CharField(max_length=250)
    du_an = models.ForeignKey(DuAn, on_delete=models.PROTECT, related_name="dots")
    khu_vuc = models.ForeignKey(KhuVuc, on_delete=models.PROTECT, related_name="dots")
    don_vi_thuc_hien = models.CharField(max_length=200)
    tau = models.CharField(max_length=100)
    thiet_bi = models.CharField(max_length=150)
    phuong_phap = models.CharField(max_length=10, choices=D.choices("PHUONG_PHAP"))
    ngay_bat_dau = models.DateField()
    ngay_ket_thuc = models.DateField()
    he_toa_do = models.CharField(max_length=20, choices=D.choices("HE_TOA_DO"))
    moc_do_sau = models.CharField(max_length=20, choices=D.choices("MOC_DO_SAU"))
    cap_s44 = models.CharField(max_length=12, choices=D.choices("CAP_S44"))
    tpu_ngang_m = models.FloatField(null=True, blank=True)
    tpu_dung_m = models.FloatField(null=True, blank=True)
    bao_cao = models.CharField(max_length=500, blank=True)
    ghi_chu = models.TextField(blank=True)
    tao_boi = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["-ngay_ket_thuc", "ma"]
    def __str__(self): return f"{self.ma} - {self.ten}"


class NguonDuLieu(models.Model):
    """Danh tính của một nguồn. Nội dung nằm ở PhienBanNguon."""
    ma = models.CharField(max_length=60, unique=True)
    dot = models.ForeignKey(DotKhaoSat, null=True, blank=True, on_delete=models.PROTECT, related_name="nguon")
    ten = models.CharField(max_length=250)
    loai = models.CharField(max_length=3, choices=D.choices("LOAI_NGUON"))
    vai_tro = models.CharField(max_length=14, choices=D.choices("VAI_TRO"))
    nguon_goc = models.ManyToManyField("self", symmetrical=False, related_name="dan_xuat", blank=True)
    tao_boi = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["ma"]
    def __str__(self): return f"{self.ma} - {self.ten}"


class LanNhap(models.Model):
    QUEUED, CHECKING, CHECKED, FAILED, COMMITTED, DISCARDED = "QUEUED", "CHECKING", "CHECKED", "FAILED", "COMMITTED", "DISCARDED"
    TRANG_THAI = [(QUEUED, "Chờ kiểm tra"), (CHECKING, "Đang kiểm tra"), (CHECKED, "Đã kiểm tra"),
                  (FAILED, "Lỗi hệ thống"), (COMMITTED, "Đã lưu nháp"), (DISCARDED, "Đã hủy")]
    ten_goi = models.CharField(max_length=250)
    nguoi_nhap = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    trang_thai = models.CharField(max_length=10, choices=TRANG_THAI, default=QUEUED)
    sha256_goi = models.CharField(max_length=64, blank=True)
    kich_thuoc = models.BigIntegerField(default=0)
    ket_qua = models.JSONField(null=True, blank=True)
    loi_he_thong = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    class Meta: ordering = ["-created_at"]


class PhienBanNguon(models.Model):
    nguon = models.ForeignKey(NguonDuLieu, on_delete=models.CASCADE, related_name="phien_ban")
    so_phien_ban = models.PositiveIntegerField()
    trang_thai = models.CharField(max_length=10, choices=D.TRANG_THAI, default=D.NHAP)
    lan_nhap = models.ForeignKey(LanNhap, null=True, blank=True, on_delete=models.SET_NULL, related_name="phien_ban")
    ngay_do = models.DateField(null=True, blank=True)
    epsg_nguon = models.CharField(max_length=20, blank=True)
    quy_uoc_z = models.CharField(max_length=10, blank=True)
    moc_do_sau = models.CharField(max_length=20, blank=True)   # ghi đè; trống = kế thừa đợt
    cap_s44 = models.CharField(max_length=12, blank=True)      # ghi đè; trống = kế thừa đợt
    catzoc = models.CharField(max_length=2, blank=True)
    tai_lieu_kem = models.JSONField(default=list, blank=True)
    ghi_chu = models.TextField(blank=True)
    # Dữ liệu hệ thống tự tính
    footprint = models.MultiPolygonField(srid=4326, null=True, blank=True)
    so_doi_tuong = models.BigIntegerField(null=True, blank=True)
    z_min = models.FloatField(null=True, blank=True)
    z_max = models.FloatField(null=True, blank=True)
    crs_doc = models.CharField(max_length=100, blank=True)
    thong_ke = models.JSONField(default=dict, blank=True)
    # Quy trình
    nguoi_nhap = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    nguoi_duyet = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    duyet_luc = models.DateTimeField(null=True, blank=True)
    ly_do = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nguon_id", "-so_phien_ban"]
        constraints = [models.UniqueConstraint(fields=["nguon", "so_phien_ban"], name="uniq_nguon_phienban")]

    # --- giá trị hiệu lực (kế thừa từ đợt) ---
    def hieu_luc(self, field):
        v = getattr(self, field)
        if v: return v
        dot = self.nguon.dot
        if not dot: return ""
        return {"moc_do_sau": dot.moc_do_sau, "cap_s44": dot.cap_s44, "epsg_nguon": dot.he_toa_do}.get(field, "")


class Tep(models.Model):
    CHINH, PHU, TAI_LIEU = "CHINH", "PHU", "TAI_LIEU"
    phien_ban = models.ForeignKey(PhienBanNguon, on_delete=models.CASCADE, related_name="tep")
    duong_dan = models.CharField(max_length=600)     # tương đối trong gói
    vai = models.CharField(max_length=10, default=CHINH)
    kich_thuoc = models.BigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    luu_tru = models.CharField(max_length=200)       # đường dẫn trong STORE_ROOT


class NhatKy(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    thoi_gian = models.DateTimeField(auto_now_add=True)
    doi_tuong = models.CharField(max_length=40)
    doi_tuong_id = models.CharField(max_length=40, blank=True)
    hanh_dong = models.CharField(max_length=40)
    chi_tiet = models.JSONField(default=dict, blank=True)
    class Meta: ordering = ["-thoi_gian", "-id"]
