from django.contrib.gis import admin
from . import models

for m in (models.DuAn, models.DotKhaoSat, models.NguonDuLieu, models.PhienBanNguon, models.Tep, models.LanNhap, models.NhatKy):
    admin.site.register(m)
admin.site.register(models.KhuVuc, admin.GISModelAdmin)
