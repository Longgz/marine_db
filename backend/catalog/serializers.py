import json

from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from rest_framework import serializers

from accounts.permissions import *  # noqa
from .models import DotKhaoSat, DuAn, KhuVuc


class GeoJSONField(serializers.Field):
    """GeoJSON Polygon/MultiPolygon <-> MultiPolygon(4326)."""

    def to_representation(self, value):
        return json.loads(value.geojson) if value else None

    def to_internal_value(self, data):
        if data in (None, ""):
            return None
        try:
            g = GEOSGeometry(json.dumps(data), srid=4326)
        except Exception:
            raise serializers.ValidationError("GeoJSON không hợp lệ.")
        if not g.valid:
            g = g.buffer(0)
        if g.geom_type == "Polygon":
            g = MultiPolygon(g, srid=4326)
        if g.geom_type != "MultiPolygon" or g.empty:
            raise serializers.ValidationError("Cần Polygon hoặc MultiPolygon.")
        return g


class DuAnSerializer(serializers.ModelSerializer):
    class Meta:
        model = DuAn
        fields = ["id", "ma", "ten", "don_vi_chu_tri", "nam", "ghi_chu"]


class KhuVucSerializer(serializers.ModelSerializer):
    ranh = GeoJSONField(required=False, allow_null=True)
    co_ranh = serializers.SerializerMethodField()

    class Meta:
        model = KhuVuc
        fields = ["id", "ma", "ten", "vung_bien", "ghi_chu", "ranh", "co_ranh"]

    def get_co_ranh(self, o):
        return o.ranh is not None


class DotSerializer(serializers.ModelSerializer):
    du_an_ma = serializers.CharField(source="du_an.ma", read_only=True)
    khu_vuc_ma = serializers.CharField(source="khu_vuc.ma", read_only=True)
    so_nguon = serializers.IntegerField(source="nguon.count", read_only=True)

    class Meta:
        model = DotKhaoSat
        fields = ["id", "ma", "ten", "du_an", "du_an_ma", "khu_vuc", "khu_vuc_ma", "don_vi_thuc_hien", "tau", "thiet_bi",
                  "phuong_phap", "ngay_bat_dau", "ngay_ket_thuc", "he_toa_do", "moc_do_sau", "cap_s44",
                  "tpu_ngang_m", "tpu_dung_m", "bao_cao", "ghi_chu", "so_nguon"]

    def validate(self, a):
        s, e = a.get("ngay_bat_dau", getattr(self.instance, "ngay_bat_dau", None)), a.get("ngay_ket_thuc", getattr(self.instance, "ngay_ket_thuc", None))
        if s and e and e < s:
            raise serializers.ValidationError("ngay_ket_thuc trước ngay_bat_dau.")
        return a
