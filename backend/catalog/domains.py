"""Danh mục giá trị chuẩn. NGUỒN DUY NHẤT cho backend, API và file Excel mẫu.
Không import Django ở đây để tools/build_template.py dùng lại được."""

LISTS = {
    "LOAI_NGUON": [
        ("XYZ", "Điểm độ sâu dạng văn bản: XYZ / DAT / CSV / TXT"),
        ("TIF", "Raster độ sâu GeoTIFF / DEM"),
        ("TIN", "ESRI TIN (kèm shapefile đường bao *_hull.shp)"),
        ("SHP", "Shapefile: điểm, đường hoặc vùng (chọn thêm vai_tro)"),
        ("ENC", "Hải đồ điện tử S-57 (.000), chỉ để tham chiếu"),
    ],
    "VAI_TRO": [
        ("DO_TRUC_TIEP", "Số liệu đo thực địa (điểm / lưới / TIN): được tính là ĐÃ ĐO"),
        ("KHAI_BAO", "Ranh hoặc tuyến khảo sát do đơn vị khai báo: tính là đã đo ở mức khai báo"),
        ("THAM_CHIEU", "Trích từ hải đồ / ENC / nguồn thứ cấp: KHÔNG tính là đã đo"),
        ("DOI_TUONG", "Đối tượng chuyên đề (chướng ngại vật, phao tiêu, vùng đánh giá): hiển thị, KHÔNG tính là đã đo"),
    ],
    "PHUONG_PHAP": [
        ("MBES", "Đa tia"), ("SBES", "Đơn tia"), ("LIDAR", "LiDAR đo sâu"),
        ("SSS", "Side scan sonar"), ("KHAC", "Khác (ghi rõ ở ghi_chu)"),
    ],
    "MOC_DO_SAU": [
        ("ZERO_HAI_DO", "Số 0 độ sâu của hải đồ / khu vực (ghi trạm tham chiếu ở ghi_chu)"),
        ("LAT", "Lowest Astronomical Tide"),
        ("MSL", "Mực nước biển trung bình"),
        ("MLLW", "Mean Lower Low Water"),
        ("HON_DAU", "Hệ độ cao quốc gia (Hòn Dấu)"),
        ("CHUA_RO", "Chưa xác định: nguồn bị gắn cờ, không được duyệt"),
    ],
    "CAP_S44": [
        ("EXCLUSIVE", "IHO S-44 Exclusive (chỉ có ở phiên bản S-44 mới)"),
        ("SPECIAL", "IHO S-44 Special"), ("ORDER_1A", "IHO S-44 Order 1a"),
        ("ORDER_1B", "IHO S-44 Order 1b"), ("ORDER_2", "IHO S-44 Order 2"),
        ("CHUA_DG", "Chưa đánh giá (không tự suy ra)"),
    ],
    "CATZOC": [
        ("A1", "Độ tin cậy cao nhất"), ("A2", "Cao"), ("B", "Khá"),
        ("C", "Thấp"), ("D", "Rất thấp"), ("U", "Chưa đánh giá"),
    ],
    "QUY_UOC_Z": [
        ("SAU_DUONG", "Z là độ sâu, dương hướng xuống"),
        ("Z_CAO_DO", "Z là cao độ, âm là dưới mốc (hệ thống đổi dấu khi hiển thị độ sâu)"),
        ("KHONG_AD", "Không áp dụng (vùng, đường, ENC)"),
    ],
    "HE_TOA_DO": [
        ("EPSG:4326", "WGS 84 (kinh vĩ độ)"), ("EPSG:4756", "VN-2000 (kinh vĩ độ)"),
        ("EPSG:3405", "VN-2000 / UTM zone 48N"), ("EPSG:3406", "VN-2000 / UTM zone 49N"),
        ("EPSG:32648", "WGS 84 / UTM zone 48N"), ("EPSG:32649", "WGS 84 / UTM zone 49N"),
        ("KHAC_PRJ", "Hệ khác (vd VN-2000 múi 3° kinh tuyến trục địa phương): BẮT BUỘC kèm tệp .prj"),
    ],
}

def codes(name):
    return [c for c, _ in LISTS[name]]

def choices(name):
    return [(c, c) for c, _ in LISTS[name]]

# Trạng thái phiên bản nguồn (do hệ thống quản lý, KHÔNG có trong Excel)
NHAP, CHO_DUYET, DA_DUYET, THAY_THE, LUU_TRU = "NHAP", "CHO_DUYET", "DA_DUYET", "THAY_THE", "LUU_TRU"
TRANG_THAI = [(NHAP, "Nháp"), (CHO_DUYET, "Chờ duyệt"), (DA_DUYET, "Đã duyệt"),
              (THAY_THE, "Thay thế"), (LUU_TRU, "Lưu trữ")]

# Vai trò người dùng
VIEWER, EDITOR, REVIEWER, ADMIN = "VIEWER", "EDITOR", "REVIEWER", "ADMIN"
ROLES = [(VIEWER, "Người xem"), (EDITOR, "Chuyên viên nhập"),
         (REVIEWER, "Kiểm soát chất lượng"), (ADMIN, "Quản trị")]

# Loại nguồn cần khai báo quy ước Z
CAN_QUY_UOC_Z = ("XYZ", "TIF", "TIN")

# Cột của mẫu Excel v1.1 (khóa máy đọc). Dùng chung cho importer và bộ dựng mẫu.
COT_DOT = ["ma_dot", "ten_dot", "ma_du_an", "ma_khu_vuc", "don_vi_thuc_hien", "tau_khao_sat", "thiet_bi",
           "phuong_phap", "ngay_bat_dau", "ngay_ket_thuc", "he_toa_do_epsg", "moc_do_sau", "cap_s44",
           "do_khong_dam_bao_ngang_m", "do_khong_dam_bao_dung_m", "bao_cao", "ghi_chu"]
COT_NGUON = ["ma_nguon", "ma_dot", "ten_nguon", "loai_nguon", "vai_tro", "duong_dan_trong_goi", "ngay_do",
             "epsg_nguon", "quy_uoc_z", "moc_do_sau", "cap_s44", "catzoc", "ma_nguon_goc", "tai_lieu_kem",
             "sha256", "ghi_chu"]
COT_DU_AN = ["ma_du_an", "ten_du_an", "don_vi_chu_tri", "nam", "ghi_chu"]
COT_KHU_VUC = ["ma_khu_vuc", "ten_khu_vuc", "vung_bien", "ghi_chu"]
