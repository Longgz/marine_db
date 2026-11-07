import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get

SECRET_KEY = env("SECRET_KEY", "dev-only-change-me")
DEBUG = env("DEBUG", "0") == "1"
ALLOWED_HOSTS = [h for h in env("ALLOWED_HOSTS", "*").split(",") if h]
CSRF_TRUSTED_ORIGINS = [o for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework", "rest_framework.authtoken", "corsheaders",
    "accounts", "catalog",
]
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages"]},
}]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": {
    "ENGINE": "django.contrib.gis.db.backends.postgis",
    "NAME": env("DB_NAME", "marine"), "USER": env("DB_USER", "marine"),
    "PASSWORD": env("DB_PASSWORD", "marine"), "HOST": env("DB_HOST", "localhost"), "PORT": env("DB_PORT", "5432"),
}}
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
                             "OPTIONS": {"min_length": 8}}]
LANGUAGE_CODE = "vi"
TIME_ZONE = env("TZ", "Asia/Ho_Chi_Minh")
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/django-static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
CORS_ALLOWED_ORIGINS = [o for o in env("CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o]

# ---- Lưu trữ tệp & giới hạn nhập ----
DATA_ROOT = Path(env("DATA_ROOT", str(BASE_DIR / "data")))
STORE_ROOT = DATA_ROOT / "store"        # kho tệp bất biến, tên theo sha256
STAGING_ROOT = DATA_ROOT / "staging"    # vùng tạm khi kiểm tra gói
MAX_ZIP_BYTES = int(env("MAX_ZIP_BYTES", str(2 * 1024**3)))
MAX_UNPACKED_BYTES = int(env("MAX_UNPACKED_BYTES", str(2 * 1024**3)))
MAX_ZIP_FILES = int(env("MAX_ZIP_FILES", "2000"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # chỉ áp cho dữ liệu không phải tệp

# ---- Quy tắc nghiệp vụ cấu hình được ----
STALE_YEARS = float(env("STALE_YEARS", "5"))          # nguồn cũ hơn N năm không "đủ tốt"
UNCOVERED_PCT = float(env("UNCOVERED_PCT", "5"))      # % chưa có số liệu đo => cần khảo sát lại
TEMPLATE_FILE = BASE_DIR / "assets" / "metadata_mau_chuan.xlsx"
