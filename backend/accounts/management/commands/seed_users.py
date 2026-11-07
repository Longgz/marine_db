import os
from django.core.management.base import BaseCommand
from accounts.models import User


class Command(BaseCommand):
    help = "Tạo tài khoản mẫu cho 4 vai trò (mật khẩu lấy từ biến môi trường hoặc mặc định cho DEMO)."

    def handle(self, *a, **o):
        pw = os.environ.get("SEED_PASSWORD", "ChangeMe#2026")
        for username, role in [("admin", "ADMIN"), ("reviewer", "REVIEWER"), ("editor", "EDITOR"), ("viewer", "VIEWER")]:
            u, created = User.objects.get_or_create(username=username, defaults={"role": role})
            u.role = role
            u.is_staff = role == "ADMIN"
            u.is_superuser = role == "ADMIN"
            if created:
                u.set_password(pw)
            u.save()
            self.stdout.write(f"{'tạo' if created else 'có sẵn'}: {username} ({role})")
        self.stdout.write(self.style.WARNING("Đổi mật khẩu ngay trước khi dùng thật."))
