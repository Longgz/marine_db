import time

from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.ingest.pipeline import run_check_safely
from catalog.models import LanNhap


class Command(BaseCommand):
    help = "Worker: kiểm tra các gói ZIP đang chờ. Chạy liên tục (docker service 'worker') hoặc --once."

    def add_arguments(self, p):
        p.add_argument("--once", action="store_true", help="xử lý hết hàng đợi rồi thoát")
        p.add_argument("--interval", type=float, default=3.0)

    def handle(self, *a, once=False, interval=3.0, **o):
        self.stdout.write("Worker khởi động.")
        while True:
            with transaction.atomic():
                lan = LanNhap.objects.select_for_update(skip_locked=True).filter(trang_thai=LanNhap.QUEUED).order_by("id").first()
                if lan:
                    lan.trang_thai = LanNhap.CHECKING
                    lan.save(update_fields=["trang_thai"])
            if lan:
                self.stdout.write(f"Kiểm tra lần nhập #{lan.id} ({lan.ten_goi})")
                run_check_safely(lan)
                continue
            if once:
                return
            time.sleep(interval)
