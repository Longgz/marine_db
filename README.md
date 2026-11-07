# CSDL Đo đạc biển: nền hệ thống

Danh mục, tra cứu và quản trị nguồn dữ liệu đo đạc biển. Trả lời ba câu hỏi cho bất kỳ vùng biển nào người dùng vẽ:

1. **Đã đo chưa, bao giờ, bằng gì, tin cậy đến đâu?**
2. **Dữ liệu gốc ở file nào, của đợt khảo sát nào, sinh ra từ nguồn nào?**
3. **Có cần khảo sát lại không** (vùng trống, dữ liệu cũ, độ tin cậy thấp)?

**Công nghệ:** PostgreSQL 16 + PostGIS · Django 5 + DRF (GeoDjango) · Vue 3 (JavaScript, Vite) + MapLibre · Docker Compose.
Tài liệu nghiệp vụ đầy đủ ở [`docs/`](docs/): đặc tả quy trình và quy tắc giao diện.

---

## 1. Chạy bằng Docker

```bash
cp .env.example .env          # ĐỔI SECRET_KEY, DB_PASSWORD, SEED_PASSWORD
docker compose up -d --build
# mở http://localhost:8080
```

Lần chạy đầu tạo 4 tài khoản demo (nếu `SEED_DEMO_USERS=1`): `admin`, `reviewer`, `editor`, `viewer`, mật khẩu là `SEED_PASSWORD`. **Đổi mật khẩu rồi đặt `SEED_DEMO_USERS=0` khi dùng thật.**

Dịch vụ: `db` (PostGIS) · `backend` (gunicorn; tự `migrate`) · `worker` (kiểm tra gói ZIP ở nền) · `web` (nginx: giao diện + proxy `/api`, `/admin`).
Cổng DB **không** mở ra ngoài. Dữ liệu nằm ở hai volume: `pgdata` (CSDL) và `data` (kho tệp `store/` bất biến theo sha256 + vùng tạm `staging/`).

**Thử ngay với gói mẫu:** đăng nhập `editor` → Nhập dữ liệu: bị chặn vì dự án / khu vực chưa có (đúng quy tắc: chỉ quản trị tạo mới). Đăng nhập `admin` → nhập `samples/GOI_MAU_S2025_03.zip` (3 đợt, 8 nguồn) → Lưu nháp → Gửi duyệt → đăng nhập `reviewer` → Duyệt (người nhập không tự duyệt được) → mở **Bản đồ**, vẽ vùng.

## 2. Vai trò

| | Người xem | Chuyên viên | Kiểm soát CL | Quản trị |
|---|:-:|:-:|:-:|:-:|
| Xem nguồn **đã duyệt**, bản đồ, tra cứu | ✓ | ✓ | ✓ | ✓ |
| Xem nháp / chờ duyệt | — | của mình | ✓ | ✓ |
| Nhập gói, sửa metadata nháp, gửi duyệt | — | ✓ (của mình) | — | ✓ |
| Duyệt / từ chối (phải khác người nhập) | — | — | ✓ | ✓ |
| Lưu trữ nguồn, tạo dự án / khu vực / ranh | — | — | — | ✓ |
| Xem nhật ký | — | — | ✓ | ✓ |

## 3. Luồng nghiệp vụ

```
Gói ZIP (metadata.xlsx + tệp)  →  Worker kiểm tra  →  Báo cáo (lỗi chặn / cảnh báo)  →  Lưu NHÁP
      →  Gửi duyệt  →  Duyệt (người khác)  →  ĐÃ DUYỆT  →  hiện trên bản đồ / tra cứu
Nộp lại cùng ma_nguon  →  phiên bản mới (NHÁP);  khi được duyệt, bản cũ → THAY THẾ
```

Quy tắc bất biến (ghi trong mã và được kiểm thử):

- Chỉ nguồn **`DO_TRUC_TIEP`** (XYZ, TIF, TIN, SHP đo thực địa) mới tính là **đã đo**. ENC (`THAM_CHIEU`), đối tượng chuyên đề (`DOI_TUONG`) và ranh khai báo (`KHAI_BAO`) chỉ hiển thị riêng.
- Footprint XYZ = hợp **ô lưới có điểm**, không dùng bao lồi (bao lồi phủ cả chỗ chưa đo).
- `ngay_do` là ngày đo từ metadata, không bao giờ lấy từ ngày tải lên.
- Không duyệt được số liệu đo khi mốc độ sâu `CHUA_RO`, thiếu ngày đo, thiếu quy ước Z, thiếu footprint.
- Không xóa cứng nguồn đã duyệt; chỉ thay thế hoặc lưu trữ (kèm lý do). Mọi thao tác ghi vào nhật ký.
- Chuyên viên không tạo dự án / khu vực mới và không nộp phiên bản mới cho nguồn của người khác.
- Gói ZIP: chặn `../`, đường dẫn tuyệt đối, ZIP lồng, có mật khẩu, vượt 2 GiB / 2000 tệp; tệp 0 byte bị chặn.

## 4. Mẫu nhập liệu

`backend/assets/metadata_mau_chuan.xlsx` (tải ngay trong màn hình Nhập dữ liệu). **2 sheet bắt buộc** (`DOT_KHAO_SAT`, `NGUON_DU_LIEU`), 2 sheet tùy chọn (`DU_AN`, `KHU_VUC`), có ô chọn thả xuống, cột `kiem_tra` tự báo `OK / THIẾU / LỖI / CẢNH BÁO`. Danh mục giá trị nằm ở một nơi duy nhất: `backend/catalog/domains.py`; sửa xong chạy `make template` để dựng lại file Excel.

## 5. Cấu trúc

```
backend/
  config/            cấu hình Django
  accounts/          người dùng + vai trò + đăng nhập (token)
  catalog/
    domains.py       danh mục chuẩn (nguồn duy nhất cho API và Excel)
    models.py        DuAn, KhuVuc, DotKhaoSat, NguonDuLieu, PhienBanNguon, Tep, LanNhap, NhatKy
    ingest/          package.py (ZIP an toàn) · template.py (đọc Excel) · readers.py (XYZ/TIF/SHP/ENC/TIN) · pipeline.py (kiểm tra + lưu nháp)
    services/        workflow.py (quy trình duyệt) · query.py (tra cứu vùng, khoảng trống) · audit.py
    management/commands/  process_imports (worker) · clean_staging · (accounts) seed_users
    tests/           kiểm thử end-to-end bằng gói mẫu thật
frontend/            Vue 3: Tổng quan, Bản đồ, Nguồn dữ liệu, Đợt khảo sát, Nhập dữ liệu
tools/               build_template.py · make_sample_package.py · smoke_test.py
samples/             GOI_MAU_S2025_03.zip
docs/                đặc tả quy trình, quy tắc giao diện
```

## 6. API chính (`/api/`, header `Authorization: Token …`)

| Endpoint | Việc |
|---|---|
| `POST auth/login/` · `GET auth/me/` | đăng nhập, người dùng hiện tại |
| `POST lan-nhap/` (multipart `file`) → `GET lan-nhap/{id}/` → `POST lan-nhap/{id}/luu_nhap/` | nhập gói: tải lên, xem báo cáo, lưu nháp |
| `GET nguon/` · `GET nguon/{id}/` · `GET nguon/export/?dinh_dang=geojson\|csv` | danh mục, chi tiết (tệp, nguồn gốc, phiên bản, nhật ký), xuất |
| `PATCH phien-ban/{id}/` · `POST phien-ban/{id}/{gui-duyet,duyet,tu-choi,luu-tru}/` | bổ sung metadata, quy trình duyệt |
| `POST tra-cuu/vung/` | vùng vẽ (GeoJSON Polygon) → nguồn chồng lấn + kết luận 3 câu hỏi |
| `GET tra-cuu/khoang-trong/` | vùng chưa đo / cũ trong ranh khu vực quan tâm |
| `GET ban-do/footprints/` · `GET tong-quan/` · `GET tep/{id}/download/` | bản đồ, KPI, tải tệp gốc |
| `du-an/`, `khu-vuc/`, `dot-khao-sat/`, `danh-muc/`, `nhat-ky/`, `mau-excel/` | danh mục và tiện ích |

## 7. Phát triển không dùng Docker

Cần PostgreSQL + PostGIS, GDAL (kèm binding Python `osgeo`), Python 3.11+, Node 20+.

```bash
# CSDL
createdb marine && psql marine -c "CREATE EXTENSION postgis"
# backend
cd backend && pip install -r requirements.txt     # numpy PHẢI < 2 (đã ghim) vì python3-gdal biên dịch với NumPy 1.x
export DB_HOST=localhost DATA_ROOT=$PWD/data
python manage.py migrate && python manage.py seed_users
python manage.py runserver &  python manage.py process_imports &
# frontend
cd ../frontend && npm install && npm run dev       # http://localhost:5173 (proxy /api → :8000)
```

**Kiểm thử:** `make test` (backend, cần PostGIS) · `make test-ui` (giao diện) · `python tools/smoke_test.py http://localhost:8000 samples/GOI_MAU_S2025_03.zip` (máy chủ đang chạy).

## 8. Đã kiểm chứng gì, chưa kiểm chứng gì

**Đã chạy thật** (PostgreSQL 16 + PostGIS 3.4, GDAL 3.8, gunicorn, worker, nginx, gói mẫu 3 đợt / 8 nguồn):
8 bài kiểm thử backend end-to-end; smoke test toàn luồng qua HTTP (cả trực tiếp và qua nginx, gồm tải ZIP lên); 9 bài kiểm thử giao diện bằng phản hồi thật của backend; `vite build`. Quá trình này đã bắt và sửa 3 lỗi thật (xung đột NumPy 2 với GDAL, ngày Excel lưu thành `datetime`, nhãn S-44).

**Chưa kiểm chứng, cần làm trước khi dùng thật:**

- **Chưa build được image Docker** (môi trường phát triển không có Docker). Đã kiểm cú pháp `docker-compose.yml`, `entrypoint.sh`, `nginx.conf` và chạy nginx cấu hình thật, nhưng `Dockerfile` backend (Debian bookworm, GDAL 3.6) chưa được build. Lỗi có thể gặp: tên gói apt, phiên bản GDAL.
- **Chưa xem giao diện trên trình duyệt thật** (chỉ kiểm thử thành phần bằng DOM giả lập và build thành công). Cần mở thử, đặc biệt màn hình bản đồ.
- **ENC (S-57) và ESRI TIN chưa thử với file thật**; mới kiểm thử đường báo lỗi. Cần đưa file thật vào gói thử.
- **Hiệu năng dữ liệu lớn chưa đo.** Mẫu chỉ có 5.000 điểm. XYZ hàng triệu điểm nạp vào bộ nhớ (≈ 24 byte/điểm); nên đo với tệp thật.
- Tiêu chuẩn: danh mục EPSG, cấp S-44, mốc độ sâu trong `domains.py` là đề xuất; đơn vị trắc địa cần xác nhận.

## 9. Giới hạn và bước tiếp theo

1. **Chưa lưu điểm đo sâu trong CSDL:** bản đồ hiện hiển thị footprint, chưa có điểm / lưới độ sâu. Bước tiếp: vector tiles (`ST_AsMVT`) với mức chi tiết theo zoom cho điểm, COG + TiTiler cho raster.
2. **Bảo mật:** token không hết hạn, chưa giới hạn số lần đăng nhập sai, chưa HTTPS (đặt sau proxy TLS), mật khẩu chỉ yêu cầu ≥ 8 ký tự. Dữ liệu đo đạc biển / hải đồ có thể thuộc diện hạn chế: xác định mức mật và triển khai mạng nội bộ **trước** khi nạp dữ liệu thật; cân nhắc thêm trường `muc_do_bao_mat`.
3. **Nền bản đồ:** trong trang **Bản đồ**, chọn **OpenStreetMap (online)** ở ô **Nền bản đồ** để bật OSM; chọn **Không nền (offline)** để tắt. Mặc định vẫn là nền phẳng hoặc nền đã cấu hình qua `VITE_BASEMAP_TILES`. Đổi nền giữ nguyên footprint, vùng vẽ và kết quả tra cứu. OSM cần Internet và hiển thị bản quyền ở góc dưới bản đồ; chỉ tải tile cho vùng đang xem, không cung cấp tải nền offline ([chính sách tile OSM](https://operations.osmfoundation.org/policies/tiles/)). Muốn OSM bật mặc định, đặt `VITE_BASEMAP_TILES=https://tile.openstreetmap.org/{z}/{x}/{y}.png` trong `.env` khi dùng Docker (hoặc `frontend/.env` khi chạy Vite), rồi build lại frontend (`docker compose up -d --build web` với Docker). Tile nội bộ vẫn dùng URL riêng qua cùng biến cấu hình.
4. **Dung lượng:** gói 2 GiB có thể chiếm tới ~3× (ZIP + giải nén + kho). Chạy `python manage.py clean_staging` hằng đêm (cron) để dọn gói bỏ dở.
5. Chưa có: sao lưu tự động (có `make backup` cho CSDL; kho tệp cần sao lưu riêng), thông báo khi bị từ chối, phân quyền theo đơn vị, so sánh hai raster, NtM / phao tiêu / thủy triều (giai đoạn 2 theo đặc tả).
