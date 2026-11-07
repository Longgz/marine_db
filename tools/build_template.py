"""Dựng mẫu INPUT chuẩn v1.1 (metadata_mau_chuan.xlsx). Danh mục lấy từ backend/catalog/domains.py.
Chạy:  python tools/build_template.py backend/assets/metadata_mau_chuan.xlsx"""
import importlib.util, pathlib, sys
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.formatting.rule import FormulaRule
from openpyxl.utils import get_column_letter as L
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("domains", ROOT / "backend/catalog/domains.py")
D = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(D)

FONT = "Arial"
def F(size=10, **k): return Font(name=FONT, size=size, **k)
FILL = lambda c: PatternFill("solid", fgColor=c)
REQ, OPT, SYS = FILL("0F6B5C"), FILL("64748B"), FILL("334155")
DESC, EX, SYSC = FILL("EEF2F5"), FILL("FFF4CC"), FILL("F1F3F5")
thin = Side(style="thin", color="D0D7DE"); BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical="top")
DA_LAST, KV_LAST, DOT_LAST, NG_LAST = 203, 203, 503, 2003
VERSION = "v1.1"

LIST_RANGE = {}
def build_danh_muc(ws):
    ws["A1"] = "DANH MỤC DÙNG CHUNG (chỉ quản trị viên sửa). Các cột này cấp nội dung cho ô chọn thả xuống ở các sheet nhập."
    ws["A1"].font = F(11, bold=True)
    col = 1
    for name, items in D.LISTS.items():
        ws.cell(2, col, name).font = F(10, bold=True, color="FFFFFF"); ws.cell(2, col).fill = SYS; ws.cell(2, col+1).fill = SYS
        ws.cell(3, col, "ma").font = F(bold=True); ws.cell(3, col+1, "mo_ta").font = F(bold=True)
        for c in (col, col+1): ws.cell(3, c).fill = DESC
        for i, (code, desc) in enumerate(items):
            ws.cell(4+i, col, code).font = F(); ws.cell(4+i, col+1, desc).font = F(); ws.cell(4+i, col+1).alignment = WRAP
        LIST_RANGE[name] = f"DANH_MUC!${L(col)}$4:${L(col)}${3+len(items)+4}"
        ws.column_dimensions[L(col)].width = 18; ws.column_dimensions[L(col+1)].width = 52; ws.column_dimensions[L(col+2)].width = 3
        col += 3
    ws.sheet_properties.tabColor = "94A3B8"

def chain(conds):
    s = '"OK"'
    for c, m in reversed(conds): s = f'IF({c},"{m}",{s})'
    return s

def build_input(ws, cols, example, last, conds_fn, dvs, tab):
    n = len(cols); chk = L(n+1)
    for i, (key, desc, req, w, kind) in enumerate(cols, start=1):
        c = ws.cell(1, i, key); c.font = F(bold=True, color="FFFFFF"); c.fill = REQ if req is True else OPT
        c.alignment = Alignment(vertical="center"); c.border = BORDER
        d = ws.cell(2, i, ("BẮT BUỘC. " if req is True else ("CÓ ĐIỀU KIỆN. " if req == "dk" else "Tùy chọn. ")) + desc)
        d.font = F(8, italic=True); d.fill = DESC; d.alignment = WRAP; d.border = BORDER
        e = ws.cell(3, i, example[i-1]); e.font = F(italic=True, color="7A5C00"); e.fill = EX; e.border = BORDER
        e.alignment = Alignment(vertical="top", wrap_text=True)
        ws.column_dimensions[L(i)].width = w
        if kind == "date": e.number_format = "dd/mm/yyyy"
        if kind == "num": e.number_format = "0.00"
    c = ws.cell(1, n+1, "kiem_tra"); c.font = F(bold=True, color="FFFFFF"); c.fill = SYS; c.border = BORDER
    d = ws.cell(2, n+1, "Hệ thống tự điền. KHÔNG sửa. Phải là OK trước khi nộp."); d.font = F(8, italic=True); d.fill = DESC; d.alignment = WRAP; d.border = BORDER
    e = ws.cell(3, n+1, "VÍ DỤ: hệ thống bỏ qua dòng này"); e.font = F(italic=True, color="7A5C00"); e.fill = EX; e.border = BORDER
    ws.column_dimensions[chk].width = 50
    ws.row_dimensions[1].height = 22; ws.row_dimensions[2].height = 104; ws.row_dimensions[3].height = 44
    lastcol = L(n)
    for r in range(4, last+1):
        for i, (key, desc, req, w, kind) in enumerate(cols, start=1):
            cell = ws.cell(r, i); cell.font = F(); cell.border = BORDER
            if kind == "date": cell.number_format = "dd/mm/yyyy"
            elif kind == "num": cell.number_format = "0.00"
        k = ws.cell(r, n+1, f'=IF(COUNTA(A{r}:{lastcol}{r})=0,"",{chain(conds_fn(r))})')
        k.font = F(bold=True); k.fill = SYSC; k.border = BORDER
    for col_letter, rng, title in dvs:
        dv = DataValidation(type="list", formula1=rng, allow_blank=True, showErrorMessage=True, errorTitle="Giá trị không hợp lệ",
                            error="Chọn một giá trị trong danh sách (xem sheet DANH_MUC).", showInputMessage=True,
                            promptTitle=title, prompt="Chọn từ danh sách")
        ws.add_data_validation(dv); dv.add(f"{col_letter}4:{col_letter}{last}")
    for i, (key, desc, req, w, kind) in enumerate(cols, start=1):
        if kind == "date":
            dv = DataValidation(type="date", operator="greaterThan", formula1="32874", allow_blank=True, showErrorMessage=True,
                                errorTitle="Ngày không hợp lệ", error="Nhập ngày đúng dạng dd/mm/yyyy (sau 01/01/1990).")
            ws.add_data_validation(dv); dv.add(f"{L(i)}4:{L(i)}{last}")
        if kind == "num":
            dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True, showErrorMessage=True,
                                errorTitle="Số không hợp lệ", error="Nhập số >= 0 (đơn vị mét).")
            ws.add_data_validation(dv); dv.add(f"{L(i)}4:{L(i)}{last}")
    rng = f"{chk}4:{chk}{last}"
    for pre, color, fc in (("OK","D3F9D8","1B5E20"),("LỖI","FFC9C9","B71C1C"),("THIẾU","FFE8CC","9C4A00"),("CẢNH","FFF3BF","7A5C00")):
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT(${chk}4,{len(pre)})="{pre}"'], fill=FILL(color), font=Font(name=FONT, bold=True, color=fc)))
    ws.freeze_panes = "B4"; ws.sheet_properties.tabColor = tab
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:2"

def missing(letters, r): return "OR(" + ",".join(f'{c}{r}=""' for c in letters) + ")"
MA = "Mã duy nhất, chữ HOA không dấu, dùng _ hoặc -."

DU_AN_COLS = [("ma_du_an", MA + " (vd DA_2025_01). Sheet này TÙY CHỌN: bỏ qua nếu hệ thống đã có mã.", True, 16, "text"),
 ("ten_du_an", "Tên dự án / nhiệm vụ.", True, 40, "text"), ("don_vi_chu_tri", "Đơn vị chủ trì dự án.", True, 28, "text"),
 ("nam", "Năm triển khai (4 chữ số).", False, 10, "text"), ("ghi_chu", "Ghi chú tự do.", False, 30, "text")]
def du_an_conds(r):
    return [(missing("ABC", r), "THIẾU: ma_du_an, ten_du_an, don_vi_chu_tri"), (f'COUNTIF($A$4:$A${DA_LAST},A{r})>1', "LỖI: trùng ma_du_an")]
KV_COLS = [("ma_khu_vuc", MA + " (vd KV_CUALO). Sheet này TÙY CHỌN: bỏ qua nếu hệ thống đã có mã.", True, 16, "text"),
 ("ten_khu_vuc", "Tên khu vực biển.", True, 40, "text"), ("vung_bien", "Vùng biển / tỉnh ven biển (chữ tự do).", False, 28, "text"),
 ("ghi_chu", "Ghi chú tự do. Ranh khu vực vẽ trên bản đồ, không nhập ở đây.", False, 30, "text")]
def kv_conds(r):
    return [(missing("AB", r), "THIẾU: ma_khu_vuc, ten_khu_vuc"), (f'COUNTIF($A$4:$A${KV_LAST},A{r})>1', "LỖI: trùng ma_khu_vuc")]

DOT_COLS = [
 ("ma_dot", "Mã đợt duy nhất (vd SV2025_001 hoặc S2025-03)." , True, 15, "text"),
 ("ten_dot", "Tên đợt khảo sát.", True, 36, "text"),
 ("ma_du_an", "Chọn từ sheet DU_AN (hoặc mã đã có trong hệ thống).", True, 16, "text"),
 ("ma_khu_vuc", "Chọn từ sheet KHU_VUC (hoặc mã đã có trong hệ thống).", True, 16, "text"),
 ("don_vi_thuc_hien", "Đơn vị trực tiếp đo.", True, 22, "text"),
 ("tau_khao_sat", "Tên / số hiệu tàu (vd HQ-571).", True, 14, "text"),
 ("thiet_bi", "Model thiết bị (vd Kongsberg EM2040).", True, 22, "text"),
 ("phuong_phap", "Chọn: MBES, SBES, LIDAR, SSS, KHAC.", True, 16, "list"),
 ("ngay_bat_dau", "Ngày bắt đầu đo, dạng ngày Excel dd/mm/yyyy.", True, 16, "date"),
 ("ngay_ket_thuc", "Ngày kết thúc đo, dạng ngày Excel dd/mm/yyyy.", True, 16, "date"),
 ("he_toa_do_epsg", "Hệ tọa độ dữ liệu của đợt. Nếu chọn KHAC_PRJ phải kèm tệp .prj trong gói.", True, 18, "list"),
 ("moc_do_sau", "Mốc chuẩn độ sâu. Chưa biết thì chọn CHUA_RO (nguồn sẽ không được duyệt).", True, 18, "list"),
 ("cap_s44", "Cấp IHO S-44 theo đánh giá của đơn vị. Chưa đánh giá thì chọn CHUA_DG.", True, 16, "list"),
 ("do_khong_dam_bao_ngang_m", "Độ không đảm bảo vị trí ngang (m).", False, 16, "num"),
 ("do_khong_dam_bao_dung_m", "Độ không đảm bảo độ sâu (m).", False, 16, "num"),
 ("bao_cao", "Đường dẫn tương đối tới báo cáo khảo sát (PDF) trong gói.", False, 30, "text"),
 ("ghi_chu", "Ghi chú tự do.", False, 26, "text")]
def dot_conds(r):
    return [(missing("ABCDEFGHIJKLM", r), "THIẾU: còn trường bắt buộc chưa điền"),
            (f'COUNTIF($A$4:$A${DOT_LAST},A{r})>1', "LỖI: trùng ma_dot"),
            (f'OR(NOT(ISNUMBER(I{r})),NOT(ISNUMBER(J{r})))', "LỖI: ngày phải là ngày Excel (dd/mm/yyyy)"),
            (f'J{r}<I{r}', "LỖI: ngày kết thúc trước ngày bắt đầu"),
            (f'J{r}>TODAY()', "LỖI: ngày kết thúc ở tương lai"),
            (f'COUNTIF(DU_AN!$A$4:$A${DA_LAST},C{r})=0', "CẢNH BÁO: ma_du_an chưa có trong sheet DU_AN (bỏ qua nếu hệ thống đã có mã)"),
            (f'COUNTIF(KHU_VUC!$A$4:$A${KV_LAST},D{r})=0', "CẢNH BÁO: ma_khu_vuc chưa có trong sheet KHU_VUC (bỏ qua nếu hệ thống đã có mã)"),
            (f'L{r}="CHUA_RO"', "CẢNH BÁO: moc_do_sau chưa rõ, nguồn sẽ không được duyệt")]

NG_COLS = [
 ("ma_nguon", "Mã nguồn duy nhất (vd NG_SV2025_001_01). Nộp lại cùng mã = tạo phiên bản mới.", True, 20, "text"),
 ("ma_dot", "Chọn từ sheet DOT_KHAO_SAT. Chỉ ENC được để trống.", True, 17, "text"),
 ("ten_nguon", "Tên dễ hiểu của nguồn. Tránh tên như AA, test, 100_074.", True, 34, "text"),
 ("loai_nguon", "Chọn: XYZ, TIF, TIN, SHP, ENC.", True, 15, "list"),
 ("vai_tro", "DO_TRUC_TIEP, KHAI_BAO, THAM_CHIEU hoặc DOI_TUONG. ENC luôn là THAM_CHIEU.", True, 18, "list"),
 ("duong_dan_trong_goi", "Đường dẫn TƯƠNG ĐỐI trong gói ZIP, dùng dấu /. Không dùng D:\\ hay đường dẫn máy bạn.", True, 44, "text"),
 ("ngay_do", "Ngày đo của số liệu (KHÔNG phải ngày tải lên / ngày sửa file). ENC có thể để trống.", True, 16, "date"),
 ("epsg_nguon", "Chỉ điền nếu khác hệ tọa độ của đợt.", False, 16, "list"),
 ("quy_uoc_z", "Bắt buộc với XYZ, TIF, TIN: Z là độ sâu hay cao độ.", 'dk', 16, "list"),
 ("moc_do_sau", "Chỉ điền nếu khác mốc của đợt.", False, 16, "list"),
 ("cap_s44", "Chỉ điền nếu khác cấp S-44 của đợt.", False, 16, "list"),
 ("catzoc", "Bắt buộc với ENC, tùy chọn với loại khác. Không tự suy từ S-44.", 'dk', 12, "list"),
 ("ma_nguon_goc", "Các ma_nguon sinh ra nguồn này, cách nhau dấu phẩy (vd TIN -> TIF -> ENC).", False, 24, "text"),
 ("tai_lieu_kem", "Đường dẫn tương đối tới tài liệu kèm (PDF, ảnh), cách nhau dấu phẩy.", False, 30, "text"),
 ("sha256", "Mã sha256 (64 ký tự) của tệp chính để kiểm tra toàn vẹn. Không bắt buộc.", False, 22, "text"),
 ("ghi_chu", "Ghi chú tự do.", False, 24, "text")]
def ng_conds(r):
    dot = "DOT_KHAO_SAT"
    inrange = (f'IF(AND(B{r}<>"",G{r}<>""),OR(G{r}<INDEX({dot}!$I$4:$I${DOT_LAST},MATCH(B{r},{dot}!$A$4:$A${DOT_LAST},0)),'
               f'G{r}>INDEX({dot}!$J$4:$J${DOT_LAST},MATCH(B{r},{dot}!$A$4:$A${DOT_LAST},0))),FALSE)')
    return [(f'OR(A{r}="",C{r}="",D{r}="",E{r}="",F{r}="",AND(D{r}<>"ENC",G{r}=""),AND(D{r}<>"ENC",B{r}=""))', "THIẾU: còn trường bắt buộc chưa điền (ma_dot chỉ ENC được trống)"),
            (f'COUNTIF($A$4:$A${NG_LAST},A{r})>1', "LỖI: trùng ma_nguon"),
            (f'AND(G{r}<>"",NOT(ISNUMBER(G{r})))', "LỖI: ngay_do phải là ngày Excel (dd/mm/yyyy)"),
            (f'AND(G{r}<>"",G{r}>TODAY())', "LỖI: ngay_do ở tương lai"),
            (f'OR(ISNUMBER(SEARCH(":",F{r})),ISNUMBER(SEARCH("\\",F{r})))', "LỖI: đường dẫn phải tương đối, dùng dấu /"),
            (f'AND(D{r}="ENC",E{r}<>"THAM_CHIEU")', "LỖI: ENC phải có vai_tro = THAM_CHIEU"),
            (f'AND(O{r}<>"",LEN(O{r})<>64)', "LỖI: sha256 phải đủ 64 ký tự"),
            (f'AND(OR(D{r}="XYZ",D{r}="TIF",D{r}="TIN"),I{r}="")', "THIẾU: quy_uoc_z"),
            (f'AND(D{r}="ENC",L{r}="")', "THIẾU: catzoc (bắt buộc với ENC)"),
            (f'AND(B{r}<>"",COUNTIF({dot}!$A$4:$A${DOT_LAST},B{r})=0)', "CẢNH BÁO: ma_dot chưa có trong sheet DOT_KHAO_SAT (bỏ qua nếu hệ thống đã có đợt này)"),
            (inrange, "CẢNH BÁO: ngay_do nằm ngoài thời gian của đợt")]

def build_help(ws):
    ws.column_dimensions["A"].width = 26; ws.column_dimensions["B"].width = 108
    rows = [
     ("T", f"MẪU NHẬP LIỆU CHUẨN {VERSION}: DỮ LIỆU ĐO SÂU VÀO CSDL BIỂN", ""),
     ("H", "Mục đích", "Khai báo MỘT LẦN hồ sơ của một đợt khảo sát (đợt → nguồn dữ liệu) để hệ thống tự kiểm tra, rồi cho tra cứu theo vùng. Chỉ còn 2 sheet bắt buộc (DOT_KHAO_SAT, NGUON_DU_LIEU); DU_AN và KHU_VUC là tùy chọn."),
     ("H", "Ai điền gì", "DOT_KHAO_SAT, NGUON_DU_LIEU: chuyên viên đo đạc điền cho mỗi đợt.\nDU_AN, KHU_VUC: tùy chọn. Chỉ tài khoản quản trị mới tạo được dự án / khu vực mới từ sheet này; chuyên viên chỉ dùng mã đã có.\nDANH_MUC: chỉ quản trị viên sửa."),
     ("S", "Cách dùng (6 bước)", ""),
     ("R", "Bước 1", "Chuẩn bị file dữ liệu theo cấu trúc gói bên dưới."),
     ("R", "Bước 2", "Điền 1 dòng trong DOT_KHAO_SAT cho đợt đo. Dòng 3 là VÍ DỤ, nhập dữ liệu thật từ dòng 4."),
     ("R", "Bước 3", "Điền NGUON_DU_LIEU: mỗi file hoặc bộ dữ liệu là một dòng."),
     ("R", "Bước 4", "Cột kiem_tra (ngoài cùng bên phải) phải là OK. LỖI và THIẾU phải sửa. CẢNH BÁO thì xem lại."),
     ("R", "Bước 5", "Đổi tên file này thành metadata.xlsx, đặt ở GỐC gói ZIP cùng các file dữ liệu."),
     ("R", "Bước 6", "Vào Nhập dữ liệu → chọn gói ZIP → kiểm tra → xác nhận. Nguồn vào hệ thống ở trạng thái NHÁP, cần người khác duyệt."),
     ("S", "Quy tắc vàng", ""),
     ("R", "1", "Không để trống ô bắt buộc. Nếu chưa biết, chọn giá trị CHUA_RO / CHUA_DG / U. Hệ thống sẽ gắn cờ thay vì đoán."),
     ("R", "2", "ngay_do là ngày ĐO thực địa. Tuyệt đối không dùng ngày tải lên hoặc ngày sửa file."),
     ("R", "3", "Đường dẫn luôn TƯƠNG ĐỐI trong gói ZIP, dấu /, không có D:\\ hay tên máy."),
     ("R", "4", "Ngày phải là ngày Excel (dd/mm/yyyy), không gõ chữ."),
     ("R", "5", "Mã (ma_*) viết HOA, không dấu, không khoảng trắng, dùng _ hoặc -. Nộp lại cùng mã = phiên bản mới của nguồn đó."),
     ("R", "6", "Không nhập điểm đo sâu vào Excel. Điểm / lưới để ở file (XYZ, TIF…) và khai báo ở NGUON_DU_LIEU."),
     ("R", "7", "Người nhập không tự duyệt. Trạng thái duyệt do hệ thống quản lý, không có cột trạng thái trong mẫu."),
     ("R", "8", "vai_tro quyết định việc tính 'đã đo': chỉ DO_TRUC_TIEP được tính. KHAI_BAO, THAM_CHIEU, DOI_TUONG chỉ hiển thị riêng."),
     ("R", "9", "cap_s44, moc_do_sau, epsg_nguon ở sheet nguồn là GHI ĐÈ tùy chọn; để trống thì nguồn kế thừa từ đợt."),
     ("S", "Chú giải màu", ""),
     ("L1", "Tiêu đề xanh đậm", "Cột BẮT BUỘC"),
     ("L2", "Tiêu đề xám xanh", "Cột tùy chọn (hoặc có điều kiện, xem dòng 2 của cột)"),
     ("L3", "Tiêu đề xám đen", "Cột hệ thống (kiem_tra): không sửa"),
     ("L4", "Dòng 3 vàng nhạt", "VÍ DỤ: hệ thống bỏ qua. Dữ liệu thật từ dòng 4"),
     ("S", "Cấu trúc gói ZIP", ""),
     ("C", "", "GOI_SV2025_001.zip\n├── metadata.xlsx                  (file này, đổi tên)\n├── 01_Bathymetry/\n│   ├── Processed/DO_SAU_SV2025_001.xyz\n│   └── Grid/LUOI_SV2025_001.tif\n├── 02_Reference/\n│   └── ENC/VN310074.000\n└── 03_Documents/\n    └── BAO_CAO_SV2025_001.pdf\n\nTên thư mục tự do: hệ thống chỉ đọc đường dẫn khai báo trong Excel.\nGiới hạn: tối đa 2,0 GiB, 2000 tệp, không ZIP lồng nhau, không đặt mật khẩu.\nTIN: để cả thư mục TIN và kèm <ten_tin>_hull.shp cùng thư mục cha (xuất từ ArcGIS: TinDomain).\nShapefile: đủ .shp .shx .dbf .prj. Hệ KHAC_PRJ: kèm tệp .prj cùng tên với file dữ liệu."),
     ("S", "Giả định cần xác nhận", ""),
     ("R", "A", "Danh sách trong DANH_MUC (mã EPSG, cấp S-44, mô tả CATZOC, các mốc độ sâu) là bản đề xuất ban đầu. Đơn vị trắc địa / thủy đạc cần đối chiếu rồi chỉnh trước khi dùng chính thức."),
     ("R", "B", "Các giá trị trong dòng VÍ DỤ là giả lập, chỉ minh họa định dạng."),
    ]
    r = 1
    for kind, a, b in rows:
        ca, cb = ws.cell(r, 1, a), ws.cell(r, 2, b); ca.font = F(); cb.font = F(); cb.alignment = WRAP; ca.alignment = WRAP
        if kind == "T":
            ca.font = F(14, bold=True); ws.row_dimensions[r].height = 28
            ws.merge_cells(start_row=r, end_row=r, start_column=1, end_column=2); ca.alignment = Alignment(vertical="center", wrap_text=False)
        elif kind == "S": ca.font = F(11, bold=True, color="FFFFFF"); ca.fill = SYS; cb.fill = SYS
        elif kind == "H": ca.font = F(bold=True); ws.row_dimensions[r].height = 16 * max(2, b.count("\n") + 1 + len(b)//110)
        elif kind == "R": ca.font = F(bold=True); ws.row_dimensions[r].height = 16 * max(1, len(b)//105 + 1)
        elif kind.startswith("L"):
            ca.fill = {"L1": REQ, "L2": OPT, "L3": SYS, "L4": EX}[kind]; ca.font = F(bold=True, color=("7A5C00" if kind == "L4" else "FFFFFF"))
        elif kind == "C": cb.font = Font(name="Courier New", size=9); ws.row_dimensions[r].height = 15 * (b.count("\n") + 1)
        r += 1
    ws.sheet_properties.tabColor = "0F6B5C"; ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0

EX_DA = ["DA_2025_01", "Khảo sát địa hình đáy biển khu vực mẫu 2025", "Đơn vị khảo sát A", 2025, "VÍ DỤ giả lập"]
EX_KV = ["KV_CUALO", "Khu vực Cửa Lò – Nghệ An (ví dụ)", "Bắc Trung Bộ", "VÍ DỤ giả lập"]
EX_DOT = ["SV2025_001", "Khảo sát đa tia luồng Cửa Lò 2025", "DA_2025_01", "KV_CUALO", "Đơn vị khảo sát A", "HQ-571", "Kongsberg EM2040", "MBES",
          date(2025,4,10), date(2025,4,20), "EPSG:3405", "LAT", "ORDER_1A", 2.0, 0.3, "03_Documents/BAO_CAO_SV2025_001.pdf", "VÍ DỤ giả lập"]
EX_NG = ["NG_SV2025_001_01", "SV2025_001", "Điểm đo sâu đã xử lý SV2025_001", "XYZ", "DO_TRUC_TIEP", "01_Bathymetry/Processed/DO_SAU_SV2025_001.xyz",
         date(2025,4,18), None, "SAU_DUONG", None, None, None, None, "03_Documents/BAO_CAO_SV2025_001.pdf", None, "VÍ DỤ giả lập"]

def build(path, test_rows=None, last=None):
    global DA_LAST, KV_LAST, DOT_LAST, NG_LAST
    if last: DA_LAST, KV_LAST, DOT_LAST, NG_LAST = last
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    ws_h = wb.create_sheet("HUONG_DAN"); ws_da = wb.create_sheet("DU_AN"); ws_kv = wb.create_sheet("KHU_VUC")
    ws_dot = wb.create_sheet("DOT_KHAO_SAT"); ws_ng = wb.create_sheet("NGUON_DU_LIEU"); ws_dm = wb.create_sheet("DANH_MUC")
    build_danh_muc(ws_dm); build_help(ws_h)
    build_input(ws_da, DU_AN_COLS, EX_DA, DA_LAST, du_an_conds, [], "94A3B8")
    build_input(ws_kv, KV_COLS, EX_KV, KV_LAST, kv_conds, [], "94A3B8")
    build_input(ws_dot, DOT_COLS, EX_DOT, DOT_LAST, dot_conds, [
        ("C", f"DU_AN!$A$4:$A${DA_LAST}", "ma_du_an"), ("D", f"KHU_VUC!$A$4:$A${KV_LAST}", "ma_khu_vuc"),
        ("H", LIST_RANGE["PHUONG_PHAP"], "phuong_phap"), ("K", LIST_RANGE["HE_TOA_DO"], "he_toa_do_epsg"),
        ("L", LIST_RANGE["MOC_DO_SAU"], "moc_do_sau"), ("M", LIST_RANGE["CAP_S44"], "cap_s44")], "16A34A")
    build_input(ws_ng, NG_COLS, EX_NG, NG_LAST, ng_conds, [
        ("B", f"DOT_KHAO_SAT!$A$4:$A${DOT_LAST}", "ma_dot"), ("D", LIST_RANGE["LOAI_NGUON"], "loai_nguon"),
        ("E", LIST_RANGE["VAI_TRO"], "vai_tro"), ("H", LIST_RANGE["HE_TOA_DO"], "epsg_nguon"),
        ("I", LIST_RANGE["QUY_UOC_Z"], "quy_uoc_z"), ("J", LIST_RANGE["MOC_DO_SAU"], "moc_do_sau"),
        ("K", LIST_RANGE["CAP_S44"], "cap_s44"), ("L", LIST_RANGE["CATZOC"], "catzoc")], "16A34A")
    if test_rows:
        for sheet, rows in test_rows.items():
            for i, row in enumerate(rows):
                for j, v in enumerate(row, start=1):
                    if v is not None: wb[sheet].cell(4+i, j, v)
    wb.save(path)

# kiểm tra cột khớp domains.COT_*
assert [c[0] for c in DOT_COLS] == D.COT_DOT and [c[0] for c in NG_COLS] == D.COT_NGUON
assert [c[0] for c in DU_AN_COLS] == D.COT_DU_AN and [c[0] for c in KV_COLS] == D.COT_KHU_VUC

if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "metadata_mau_chuan.xlsx")
