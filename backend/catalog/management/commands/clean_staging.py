import shutil
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from catalog.models import LanNhap


class Command(BaseCommand):
    help = "Dọn vùng tạm của các lần nhập bị bỏ dở (chưa lưu nháp sau N ngày) và thư mục mồ côi. Nên chạy hằng đêm bằng cron."

    def add_arguments(self, p):
        p.add_argument("--days", type=int, default=7)

    def handle(self, *a, days=7, **o):
        cutoff = timezone.now() - timedelta(days=days)
        old = LanNhap.objects.filter(created_at__lt=cutoff).exclude(trang_thai__in=[LanNhap.COMMITTED, LanNhap.DISCARDED])
        n = 0
        for lan in old:
            shutil.rmtree(Path(settings.STAGING_ROOT) / str(lan.id), ignore_errors=True)
            lan.trang_thai = LanNhap.DISCARDED
            lan.save(update_fields=["trang_thai"])
            n += 1
        root = Path(settings.STAGING_ROOT)
        orphans = 0
        if root.exists():
            live = {str(i) for i in LanNhap.objects.exclude(trang_thai__in=[LanNhap.COMMITTED, LanNhap.DISCARDED]).values_list("id", flat=True)}
            for d in root.iterdir():
                if d.is_dir() and d.name not in live:
                    shutil.rmtree(d, ignore_errors=True); orphans += 1
        self.stdout.write(f"Đã hủy {n} lần nhập bỏ dở, xóa {orphans} thư mục mồ côi.")
