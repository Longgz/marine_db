from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views as v

router = DefaultRouter()
router.register("du-an", v.DuAnViewSet, basename="du-an")
router.register("khu-vuc", v.KhuVucViewSet, basename="khu-vuc")
router.register("dot-khao-sat", v.DotViewSet, basename="dot")
router.register("nguon", v.NguonViewSet, basename="nguon")
router.register("phien-ban", v.PhienBanViewSet, basename="phien-ban")
router.register("lan-nhap", v.LanNhapViewSet, basename="lan-nhap")

urlpatterns = router.urls + [
    path("danh-muc/", v.danh_muc), path("mau-excel/", v.mau_excel), path("tep/<int:pk>/download/", v.TepDownload.as_view()),
    path("ban-do/footprints/", v.footprints), path("tra-cuu/vung/", v.tra_cuu_vung), path("tra-cuu/khoang-trong/", v.khoang_trong),
    path("tong-quan/", v.tong_quan), path("nhat-ky/", v.nhat_ky),
]
