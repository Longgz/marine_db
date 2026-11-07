<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { http, errText, fmtDate, fmtNum, fmtSize, download } from '../api'
import { useAuth } from '../stores/auth'
import Badge from '../components/Badge.vue'

const route = useRoute(), router = useRouter(), auth = useAuth()
const d = ref(null), err = ref(''), msg = ref(''), tab = ref('info'), sel = ref(0), edit = reactive({}), busy = ref(false)
const pb = computed(() => d.value?.phien_ban[sel.value])
async function load() {
  try {
    d.value = (await http.get(`/nguon/${route.params.id}/`)).data
    await auth.loadLookups()
    resetEdit()
  } catch (e) { err.value = e.response?.status === 404 ? 'Không tìm thấy nguồn hoặc bạn không có quyền xem.' : errText(e) }
}
function resetEdit() {
  const p = pb.value; if (!p) return
  Object.assign(edit, { ngay_do: p.ngay_do || '', quy_uoc_z: p.quy_uoc_z, moc_do_sau: p.moc_do_sau_ghi_de, cap_s44: p.cap_s44_ghi_de, catzoc: p.catzoc, epsg_nguon: p.epsg_nguon, ghi_chu: p.ghi_chu })
}
onMounted(load)
async function act(path, body = {}, okMsg = 'Đã cập nhật.') {
  busy.value = true; msg.value = ''
  try { await http.post(`/phien-ban/${pb.value.phien_ban_id}/${path}/`, body); msg.value = okMsg; await load() }
  catch (e) { msg.value = 'Lỗi: ' + errText(e) } finally { busy.value = false }
}
async function save() {
  busy.value = true; msg.value = ''
  try { await http.patch(`/phien-ban/${pb.value.phien_ban_id}/`, { ...edit, ngay_do: edit.ngay_do || null }); msg.value = 'Đã lưu metadata.'; await load() }
  catch (e) { msg.value = 'Lỗi: ' + errText(e) } finally { busy.value = false }
}
async function reject() { const ly = prompt('Lý do từ chối (bắt buộc):'); if (ly) await act('tu-choi', { ly_do: ly }, 'Đã từ chối, trả về Nháp.') }
async function archive() { const ly = prompt('Lý do lưu trữ (bắt buộc):'); if (ly) await act('luu-tru', { ly_do: ly }, 'Đã lưu trữ.') }
async function remove() {
  if (!confirm(`Xóa phiên bản nháp v${pb.value.so_phien_ban} của "${d.value.ten}"? Không thể hoàn tác.`)) return
  try { await http.delete(`/phien-ban/${pb.value.phien_ban_id}/`); router.push('/nguon') } catch (e) { msg.value = 'Lỗi: ' + errText(e) }
}
const L = (n) => auth.lookups?.lists[n] || []
const ACTION = { NHAP_GOI: 'Nhập gói', GUI_DUYET: 'Gửi duyệt', DUYET: 'Duyệt', TU_CHOI: 'Từ chối', LUU_TRU: 'Lưu trữ', SUA_METADATA: 'Sửa metadata', XOA_NHAP: 'Xóa nháp' }
</script>
<template>
  <div v-if="err" class="callout err">{{ err }} <RouterLink to="/nguon">Quay lại danh sách</RouterLink></div>
  <div v-else-if="!d"><div class="skeleton" style="width:40%;height:28px"></div></div>
  <template v-else>
    <div class="small"><RouterLink to="/nguon">‹ Nguồn dữ liệu</RouterLink></div>
    <div class="row" style="margin:6px 0 10px"><h1>{{ d.ten }}</h1><Badge kind="loai" :value="d.loai" /><Badge kind="vai_tro" :value="d.vai_tro" /><Badge kind="trang_thai" :value="pb.trang_thai" />
      <span class="muted">{{ d.ma }}</span><span class="grow"></span>
      <select v-model="sel" @change="resetEdit" aria-label="Phiên bản"><option v-for="(v, i) in d.phien_ban" :key="v.phien_ban_id" :value="i">v{{ v.so_phien_ban }} · {{ v.trang_thai }}</option></select></div>

    <div v-if="msg" class="callout" :class="msg.startsWith('Lỗi') ? 'err' : 'ok'">{{ msg }}</div>
    <div v-if="pb.thieu.length" class="callout warn"><b>Còn thiếu để gửi duyệt / duyệt:</b><ul style="margin:4px 0 0 18px;padding:0"><li v-for="t in pb.thieu" :key="t">{{ t }}</li></ul></div>
    <div v-if="pb.ly_do && pb.trang_thai === 'NHAP'" class="callout err"><b>Bị từ chối:</b> {{ pb.ly_do }}</div>

    <div class="row" style="margin:8px 0">
      <button v-if="pb.quyen.gui_duyet && pb.trang_thai === 'NHAP'" class="primary" :disabled="busy || pb.thieu.length" @click="act('gui-duyet', {}, 'Đã gửi duyệt.')">Gửi duyệt</button>
      <button v-if="pb.quyen.duyet" class="primary" :disabled="busy || pb.thieu.length" @click="act('duyet', {}, 'Đã duyệt.')">Duyệt</button>
      <button v-if="pb.quyen.tu_choi" :disabled="busy" @click="reject">Từ chối</button>
      <button v-if="pb.quyen.luu_tru" :disabled="busy" @click="archive">Lưu trữ</button>
      <button v-if="pb.quyen.xoa" class="danger" :disabled="busy" @click="remove">Xóa nháp</button>
      <span v-if="pb.trang_thai === 'CHO_DUYET' && !pb.quyen.duyet && auth.isReviewer" class="small muted">Bạn là người nhập: cần người khác duyệt.</span>
    </div>

    <div class="tabs"><button v-for="[k, l] in [['info', 'Thông tin'], ['tep', 'Tệp'], ['goc', 'Nguồn gốc'], ['pb', 'Phiên bản'], ...(d.nhat_ky ? [['log', 'Nhật ký']] : [])]" :key="k" :class="{ on: tab === k }" @click="tab = k">{{ l }}</button></div>

    <div v-if="tab === 'info'" class="grid" style="grid-template-columns:repeat(auto-fit,minmax(340px,1fr))">
      <div class="card"><h2>Dữ liệu</h2><table><tbody>
        <tr><th>Ngày đo</th><td class="num">{{ fmtDate(pb.ngay_do) }} <span v-if="pb.tuoi_nam != null" class="muted">({{ pb.tuoi_nam }} năm)</span></td></tr>
        <tr><th>Mốc độ sâu</th><td>{{ pb.moc_do_sau || '—' }}</td></tr><tr><th>Cấp S-44</th><td><Badge kind="s44" :value="pb.cap_s44" /></td></tr>
        <tr><th>CATZOC</th><td><Badge v-if="pb.catzoc" kind="zoc" :value="pb.catzoc" /><span v-else>—</span></td></tr>
        <tr><th>Quy ước Z</th><td>{{ pb.quy_uoc_z || '—' }}</td></tr><tr><th>Hệ tọa độ đọc được</th><td>{{ pb.crs || '—' }}</td></tr>
        <tr><th>Số đối tượng</th><td class="num">{{ fmtNum(pb.so_doi_tuong, 0) }}</td></tr>
        <tr><th>Độ sâu min / max</th><td class="num">{{ fmtNum(pb.z_min, 2) }} / {{ fmtNum(pb.z_max, 2) }} m</td></tr>
        <tr><th>Người nhập</th><td>{{ pb.nguoi_nhap }}</td></tr><tr v-if="pb.nguoi_duyet"><th>Người duyệt</th><td>{{ pb.nguoi_duyet }} · {{ pb.duyet_luc?.slice(0, 10) }}</td></tr>
        <tr v-if="pb.thong_ke?.cach_tao_footprint"><th>Footprint</th><td class="small">{{ pb.thong_ke.cach_tao_footprint }}</td></tr>
        <tr v-if="pb.thong_ke?.kich_thuoc_o_luoi"><th>Footprint</th><td class="small">Hợp các ô lưới có điểm (ô ≈ {{ pb.thong_ke.kich_thuoc_o_luoi.toExponential(2) }} đơn vị tọa độ), không dùng bao lồi</td></tr>
      </tbody></table>
        <div v-if="pb.ly_do_khong_du_tot.length" class="callout warn small">Chưa "đủ tốt" để coi là đã đo mới và tin cậy: {{ pb.ly_do_khong_du_tot.join('; ') }}.</div></div>
      <div class="card" v-if="d.dot"><h2>Đợt khảo sát · {{ d.dot.ma }}</h2><table><tbody>
        <tr><th>Tên</th><td>{{ d.dot.ten }}</td></tr><tr><th>Dự án</th><td>{{ d.dot.du_an }}</td></tr><tr><th>Khu vực</th><td>{{ d.dot.khu_vuc }}</td></tr>
        <tr><th>Đơn vị thực hiện</th><td>{{ d.dot.don_vi_thuc_hien }}</td></tr><tr><th>Tàu / thiết bị</th><td>{{ d.dot.tau }} / {{ d.dot.thiet_bi }} ({{ d.dot.phuong_phap }})</td></tr>
        <tr><th>Thời gian</th><td class="num">{{ fmtDate(d.dot.ngay_bat_dau) }} → {{ fmtDate(d.dot.ngay_ket_thuc) }}</td></tr>
        <tr><th>Hệ tọa độ / mốc / S-44</th><td>{{ d.dot.he_toa_do }} · {{ d.dot.moc_do_sau }} · {{ d.dot.cap_s44 }}</td></tr></tbody></table></div>
      <div class="card" v-else><h2>Đợt khảo sát</h2><p class="muted">Nguồn tham chiếu (ENC) không thuộc đợt khảo sát nào.</p></div>
      <div v-if="pb.quyen.sua" class="card" style="grid-column:1/-1"><h2>Bổ sung / sửa metadata (bản nháp)</h2>
        <div class="form">
          <label class="field">Ngày đo<input type="date" v-model="edit.ngay_do" /></label>
          <label class="field">Quy ước Z<select v-model="edit.quy_uoc_z"><option value="">—</option><option v-for="x in L('QUY_UOC_Z')" :key="x.ma" :value="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Mốc độ sâu (ghi đè đợt)<select v-model="edit.moc_do_sau"><option value="">Kế thừa từ đợt</option><option v-for="x in L('MOC_DO_SAU')" :key="x.ma" :value="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Cấp S-44 (ghi đè đợt)<select v-model="edit.cap_s44"><option value="">Kế thừa từ đợt</option><option v-for="x in L('CAP_S44')" :key="x.ma" :value="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">CATZOC<select v-model="edit.catzoc"><option value="">—</option><option v-for="x in L('CATZOC')" :key="x.ma" :value="x.ma">{{ x.ma }}</option></select></label>
          <label class="field" style="grid-column:1/-1">Ghi chú<input v-model="edit.ghi_chu" /></label></div>
        <div class="row" style="margin-top:10px"><button class="primary" :disabled="busy" @click="save">Lưu metadata</button></div></div>
    </div>

    <div v-if="tab === 'tep'" class="card"><table>
      <thead><tr><th>Đường dẫn trong gói</th><th>Vai</th><th class="right">Dung lượng</th><th>sha256</th><th></th></tr></thead>
      <tbody><tr v-for="t in pb.tep" :key="t.id"><td>{{ t.duong_dan }}</td><td><span class="badge soft">{{ t.vai }}</span></td><td class="right num">{{ fmtSize(t.kich_thuoc) }}</td>
        <td class="small muted" :title="t.sha256">{{ t.sha256.slice(0, 16) }}…</td><td><button class="small" @click="download(`/tep/${t.id}/download/`, t.duong_dan.split('/').pop())">Tải về</button></td></tr></tbody></table></div>

    <div v-if="tab === 'goc'" class="grid" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))">
      <div class="card"><h2>Sinh ra từ</h2><div v-if="!d.nguon_goc.length" class="muted">Không khai báo.</div>
        <div v-for="x in d.nguon_goc" :key="x.id"><Badge kind="loai" :value="x.loai" /> <RouterLink :to="`/nguon/${x.id}`">{{ x.ten }}</RouterLink> <span class="small muted">{{ x.ma }}</span></div></div>
      <div class="card"><h2>Dùng để tạo</h2><div v-if="!d.dan_xuat.length" class="muted">Chưa có nguồn nào dẫn xuất.</div>
        <div v-for="x in d.dan_xuat" :key="x.id"><Badge kind="loai" :value="x.loai" /> <RouterLink :to="`/nguon/${x.id}`">{{ x.ten }}</RouterLink> <span class="small muted">{{ x.ma }}</span></div></div></div>

    <div v-if="tab === 'pb'" class="card"><table><thead><tr><th>Phiên bản</th><th>Trạng thái</th><th>Ngày đo</th><th>Người nhập</th><th>Người duyệt</th></tr></thead>
      <tbody><tr v-for="v in d.phien_ban" :key="v.phien_ban_id"><td>v{{ v.so_phien_ban }}</td><td><Badge kind="trang_thai" :value="v.trang_thai" /></td><td class="num">{{ fmtDate(v.ngay_do) }}</td><td>{{ v.nguoi_nhap }}</td><td>{{ v.nguoi_duyet || '—' }}</td></tr></tbody></table></div>

    <div v-if="tab === 'log' && d.nhat_ky" class="card"><table><thead><tr><th>Thời gian</th><th>Người</th><th>Hành động</th><th>Chi tiết</th></tr></thead>
      <tbody><tr v-for="(n, i) in d.nhat_ky" :key="i"><td class="num small">{{ n.thoi_gian.slice(0, 16).replace('T', ' ') }}</td><td>{{ n.nguoi }}</td><td>{{ ACTION[n.hanh_dong] || n.hanh_dong }}</td><td class="small muted">{{ JSON.stringify(n.chi_tiet) }}</td></tr></tbody></table></div>
  </template>
</template>
