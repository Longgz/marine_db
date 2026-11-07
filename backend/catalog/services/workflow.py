"""Quy trình phiên bản nguồn: Nháp → Chờ duyệt → Đã duyệt → Thay thế / Lưu trữ."""
import datetime as dt

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from catalog import domains as D
from catalog.models import PhienBanNguon
from .audit import log


class WorkflowError(Exception):
    pass


EDITABLE = ("ngay_do", "epsg_nguon", "quy_uoc_z", "moc_do_sau", "cap_s44", "catzoc", "ghi_chu")
CHOICE_OF = {"epsg_nguon": "HE_TOA_DO", "quy_uoc_z": "QUY_UOC_Z", "moc_do_sau": "MOC_DO_SAU", "cap_s44": "CAP_S44", "catzoc": "CATZOC"}


def can_edit(pb, user):
    return pb.trang_thai == D.NHAP and (user.is_admin_role or (user.is_editor and pb.nguoi_nhap_id == user.id))


def blockers(pb):
    """Những gì còn thiếu để gửi duyệt / duyệt. Rỗng = đủ điều kiện."""
    out, ng = [], pb.nguon
    if ng.loai != "ENC" and not ng.dot_id:
        out.append("Chưa gắn đợt khảo sát.")
    if ng.loai != "ENC" and not pb.ngay_do:
        out.append("Thiếu ngày đo.")
    if not pb.footprint or pb.footprint.empty:
        out.append("Thiếu footprint hợp lệ.")
    if ng.loai in D.CAN_QUY_UOC_Z and not pb.quy_uoc_z:
        out.append("Thiếu quy ước Z (SAU_DUONG / Z_CAO_DO).")
    if ng.loai == "ENC" and not pb.catzoc:
        out.append("ENC thiếu CATZOC.")
    if ng.vai_tro == "DO_TRUC_TIEP":
        moc = pb.hieu_luc("moc_do_sau")
        if not moc or moc == "CHUA_RO":
            out.append("Mốc độ sâu chưa xác định (CHUA_RO): không được duyệt số liệu đo.")
    return out


def tuoi_nam(ngay, today=None):
    if not ngay:
        return None
    return round(((today or dt.date.today()) - ngay).days / 365.25, 1)


def danh_gia(pb, today=None):
    """Nguồn có 'đủ tốt' để coi là bằng chứng đã đo mới và đủ tin cậy? → (bool, lý do, tuổi năm)."""
    reasons, age = [], tuoi_nam(pb.ngay_do, today)
    if pb.nguon.vai_tro != "DO_TRUC_TIEP":
        reasons.append("Không phải số liệu đo trực tiếp")
    if age is None:
        reasons.append("Không rõ ngày đo")
    elif age > settings.STALE_YEARS:
        reasons.append(f"Dữ liệu cũ ({age} năm)")
    moc = pb.hieu_luc("moc_do_sau")
    if not moc or moc == "CHUA_RO":
        reasons.append("Mốc độ sâu chưa rõ")
    s44 = pb.hieu_luc("cap_s44")
    if not s44 or s44 == "CHUA_DG":
        reasons.append("Chưa đánh giá cấp S-44")
    return not reasons, reasons, age


def update_metadata(pb, user, data):
    if not can_edit(pb, user):
        raise WorkflowError("Chỉ sửa được phiên bản NHÁP của chính mình (hoặc quản trị).")
    before, changed = {}, {}
    for k in EDITABLE:
        if k not in data:
            continue
        v = data[k]
        if k in CHOICE_OF and v not in ("", None) and v not in D.codes(CHOICE_OF[k]):
            raise WorkflowError(f"{k}='{v}' không thuộc danh mục {CHOICE_OF[k]}.")
        if k == "ngay_do":
            try:
                v = dt.date.fromisoformat(v) if v else None
            except ValueError:
                raise WorkflowError("ngay_do phải có dạng yyyy-mm-dd.")
            if v and v > dt.date.today():
                raise WorkflowError("ngay_do ở tương lai.")
        before[k], changed[k] = str(getattr(pb, k) or ""), v
        setattr(pb, k, v if v is not None else ("" if k != "ngay_do" else None))
    pb.save()
    log(user, "PhienBanNguon", pb.id, "SUA_METADATA", truoc=before, sau={k: str(v or "") for k, v in changed.items()})


def submit(pb, user):
    if pb.trang_thai != D.NHAP:
        raise WorkflowError("Chỉ gửi duyệt phiên bản đang NHÁP.")
    if not can_edit(pb, user):
        raise WorkflowError("Chỉ người nhập (hoặc quản trị) mới gửi duyệt.")
    b = blockers(pb)
    if b:
        raise WorkflowError("Còn thiếu: " + " ".join(b))
    pb.trang_thai = D.CHO_DUYET
    pb.ly_do = ""
    pb.save(update_fields=["trang_thai", "ly_do"])
    log(user, "PhienBanNguon", pb.id, "GUI_DUYET")


@transaction.atomic
def approve(pb, user):
    if not user.is_reviewer:
        raise WorkflowError("Chỉ Kiểm soát chất lượng hoặc Quản trị mới duyệt.")
    if pb.trang_thai != D.CHO_DUYET:
        raise WorkflowError("Chỉ duyệt phiên bản đang CHỜ DUYỆT.")
    if pb.nguoi_nhap_id == user.id:
        raise WorkflowError("Người duyệt phải khác người nhập (kiểm soát chéo).")
    b = blockers(pb)
    if b:
        raise WorkflowError("Không đủ điều kiện duyệt: " + " ".join(b))
    pb.trang_thai, pb.nguoi_duyet, pb.duyet_luc, pb.ly_do = D.DA_DUYET, user, timezone.now(), ""
    pb.save(update_fields=["trang_thai", "nguoi_duyet", "duyet_luc", "ly_do"])
    old = PhienBanNguon.objects.filter(nguon=pb.nguon, trang_thai=D.DA_DUYET).exclude(pk=pb.pk)
    ids = list(old.values_list("id", flat=True))
    old.update(trang_thai=D.THAY_THE)
    log(user, "PhienBanNguon", pb.id, "DUYET", thay_the=ids)


def reject(pb, user, ly_do):
    if not user.is_reviewer:
        raise WorkflowError("Chỉ Kiểm soát chất lượng hoặc Quản trị mới từ chối.")
    if pb.trang_thai != D.CHO_DUYET:
        raise WorkflowError("Chỉ từ chối phiên bản đang CHỜ DUYỆT.")
    if not (ly_do or "").strip():
        raise WorkflowError("Từ chối phải ghi lý do.")
    pb.trang_thai, pb.ly_do = D.NHAP, ly_do.strip()
    pb.save(update_fields=["trang_thai", "ly_do"])
    log(user, "PhienBanNguon", pb.id, "TU_CHOI", ly_do=ly_do.strip())


def archive(pb, user, ly_do):
    if not user.is_admin_role:
        raise WorkflowError("Chỉ Quản trị mới lưu trữ.")
    if pb.trang_thai not in (D.DA_DUYET, D.THAY_THE):
        raise WorkflowError("Chỉ lưu trữ phiên bản đã duyệt hoặc đã bị thay thế.")
    if not (ly_do or "").strip():
        raise WorkflowError("Lưu trữ phải ghi lý do.")
    pb.trang_thai, pb.ly_do = D.LUU_TRU, ly_do.strip()
    pb.save(update_fields=["trang_thai", "ly_do"])
    log(user, "PhienBanNguon", pb.id, "LUU_TRU", ly_do=ly_do.strip())


@transaction.atomic
def delete_draft(pb, user):
    if not can_edit(pb, user):
        raise WorkflowError("Chỉ xóa được phiên bản NHÁP của chính mình (hoặc quản trị).")
    ng = pb.nguon
    pid = pb.id
    pb.delete()
    if not ng.phien_ban.exists() and not ng.dan_xuat.exists():
        ng.delete()
    log(user, "PhienBanNguon", pid, "XOA_NHAP", nguon=ng.ma)
