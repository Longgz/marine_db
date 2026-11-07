"""Smoke test trên máy chủ ĐANG CHẠY (gunicorn + worker): đi hết luồng nghiệp vụ qua HTTP thật.
Dùng: python tools/smoke_test.py http://localhost:8000 samples/GOI_MAU_S2025_03.zip [--dump fixtures.json]
Cần tài khoản demo từ `manage.py seed_users` (mật khẩu SEED_PASSWORD, mặc định ChangeMe#2026)."""
import json, os, sys, time
import requests

base, zip_path = sys.argv[1].rstrip("/"), sys.argv[2]
dump = sys.argv[sys.argv.index("--dump") + 1] if "--dump" in sys.argv else None
PW = os.environ.get("SEED_PASSWORD", "ChangeMe#2026")
out, ok = {}, True

def check(cond, label):
    global ok
    print(("  ✓ " if cond else "  ✗ ") + label); ok &= bool(cond)

def session(user):
    r = requests.post(f"{base}/api/auth/login/", json={"username": user, "password": PW}); r.raise_for_status()
    s = requests.Session(); s.headers["Authorization"] = "Token " + r.json()["token"]; return s

admin, reviewer, editor, viewer = (session(u) for u in ("admin", "reviewer", "editor", "viewer"))
check(requests.get(f"{base}/api/nguon/").status_code == 401, "không token → 401")
check(requests.post(f"{base}/api/auth/login/", json={"username": "admin", "password": "sai"}).status_code == 400, "sai mật khẩu → 400")
out["danh_muc"] = admin.get(f"{base}/api/danh-muc/").json()
check(admin.get(f"{base}/api/mau-excel/").content[:2] == b"PK", "tải mẫu Excel (xlsx)")

print("Nhập gói:")
with open(zip_path, "rb") as f:
    lan = admin.post(f"{base}/api/lan-nhap/", files={"file": (os.path.basename(zip_path), f, "application/zip")}).json()
for _ in range(60):
    rep = admin.get(f"{base}/api/lan-nhap/{lan['id']}/").json()
    if rep["trang_thai"] not in ("QUEUED", "CHECKING"): break
    time.sleep(1)
check(rep["trang_thai"] == "CHECKED" and not rep["tong"]["co_loi_chan"], f"worker kiểm tra xong: {rep['tong']}")
out["lan_nhap_checked"] = rep
r = admin.post(f"{base}/api/lan-nhap/{lan['id']}/luu_nhap/"); check(r.status_code == 200, f"lưu nháp: {r.json().get('da_tao', {}).get('dot')} đợt mới")
out["lan_nhap_committed"] = r.json()

print("Quy trình duyệt:")
rows = admin.get(f"{base}/api/nguon/?page_size=100").json()["results"]
check(len(rows) == 8 and all(x["trang_thai"] == "NHAP" for x in rows), "8 nguồn ở trạng thái Nháp")
check(viewer.get(f"{base}/api/nguon/").json()["count"] == 0, "người xem chưa thấy nguồn nháp")
for x in rows: assert admin.post(f"{base}/api/phien-ban/{x['phien_ban_id']}/gui-duyet/").status_code == 200
check(admin.post(f"{base}/api/phien-ban/{rows[0]['phien_ban_id']}/duyet/").status_code == 400, "người nhập không tự duyệt")
for x in rows: assert reviewer.post(f"{base}/api/phien-ban/{x['phien_ban_id']}/duyet/").status_code == 200
check(viewer.get(f"{base}/api/nguon/").json()["count"] == 8, "người xem thấy 8 nguồn đã duyệt")

print("Tra cứu:")
kv = admin.get(f"{base}/api/khu-vuc/").json()[0]
admin.patch(f"{base}/api/khu-vuc/{kv['id']}/", json={"ranh": {"type": "Polygon", "coordinates": [[[106.995, 9.995], [107.03, 9.995], [107.03, 10.02], [106.995, 10.02], [106.995, 9.995]]]}})
def q(x0, y0, x1, y1):
    return viewer.post(f"{base}/api/tra-cuu/vung/", json={"geometry": {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}}).json()
a, b, c = q(107.006, 10.003, 107.014, 10.012), q(107.1, 10.1, 107.11, 10.11), q(107.0005, 10.002, 107.003, 10.008)
check(a["cau_1"]["da_do"] and not a["cau_3"]["can_khao_sat_lai"], "vùng đã đo mới: không cần khảo sát lại")
check(not b["cau_1"]["da_do"] and b["cau_3"]["can_khao_sat_lai"], "vùng ngoài mọi nguồn: khoảng trống")
check(c["cau_3"]["can_khao_sat_lai"], "vùng chỉ có tư liệu 1997: cần khảo sát lại")
gaps = viewer.get(f"{base}/api/tra-cuu/khoang-trong/").json(); check(gaps["trong_km2"] > 0 and gaps["cu_km2"] > 0, f"khoảng trống {gaps['trong_km2']} km², vùng cũ {gaps['cu_km2']} km²")
out.update(query_ok=a, query_gap=b, query_old=c, gaps=gaps)

print("Dữ liệu cho giao diện:")
lst = viewer.get(f"{base}/api/nguon/?page_size=100").json(); out["nguon_list"] = lst
detail_id = next(x["id"] for x in lst["results"] if x["ma"] == "NG-2025-004")
out["nguon_detail"] = reviewer.get(f"{base}/api/nguon/{detail_id}/").json()
out["tong_quan"] = reviewer.get(f"{base}/api/tong-quan/").json()
out["footprints"] = viewer.get(f"{base}/api/ban-do/footprints/").json()
out["dot"] = admin.get(f"{base}/api/dot-khao-sat/").json(); out["du_an"] = admin.get(f"{base}/api/du-an/").json(); out["khu_vuc"] = admin.get(f"{base}/api/khu-vuc/").json()
out["lan_nhap_list"] = admin.get(f"{base}/api/lan-nhap/").json()
tep = out["nguon_detail"]["phien_ban"][0]["tep"][0]
check(viewer.get(f"{base}/api/tep/{tep['id']}/download/").status_code == 200, "tải tệp gốc từ kho")
check(viewer.get(f"{base}/api/nhat-ky/").status_code == 403 and reviewer.get(f"{base}/api/nhat-ky/").status_code == 200, "nhật ký chỉ cho KSCL / quản trị")
if dump:
    json.dump(out, open(dump, "w"), ensure_ascii=False, default=str)
    print("  đã lưu", dump)
print("\nKẾT QUẢ:", "TẤT CẢ ĐẠT" if ok else "CÓ LỖI"); sys.exit(0 if ok else 1)
