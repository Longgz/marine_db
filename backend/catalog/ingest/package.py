"""Giải nén gói ZIP an toàn: chặn zip-slip, ZIP lồng, mật khẩu, vượt giới hạn."""
import hashlib
import shutil
import zipfile
from pathlib import Path, PurePosixPath

from django.conf import settings


class PackageError(Exception):
    pass


def sha256_file(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(block), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_extract(zip_path, dest):
    """Trả về danh sách đường dẫn tương đối (posix) của các tệp đã giải nén."""
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise PackageError("Tệp không phải ZIP hợp lệ hoặc bị hỏng.")
    infos = [i for i in zf.infolist()
             if not i.is_dir() and not i.filename.startswith("__MACOSX/") and not i.filename.endswith(".DS_Store")]
    if not infos:
        raise PackageError("Gói ZIP rỗng.")
    if len(infos) > settings.MAX_ZIP_FILES:
        raise PackageError(f"Gói có {len(infos)} tệp, vượt giới hạn {settings.MAX_ZIP_FILES}.")
    if sum(i.file_size for i in infos) > settings.MAX_UNPACKED_BYTES:
        raise PackageError("Dung lượng sau giải nén vượt giới hạn.")
    for i in infos:
        if i.flag_bits & 0x1:
            raise PackageError("ZIP có mật khẩu chưa được hỗ trợ.")
        name = i.filename.replace("\\", "/")
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or (len(name) > 1 and name[1] == ":"):
            raise PackageError(f"Đường dẫn không an toàn trong ZIP: {i.filename}")
        if name.lower().endswith(".zip"):
            raise PackageError(f"Không nhận ZIP lồng nhau: {i.filename}")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for i in infos:
        rel = i.filename.replace("\\", "/")
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(i) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)
        out.append(rel)
    return sorted(out)
