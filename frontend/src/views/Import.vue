<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { http, errText, fmtSize, download } from '../api'
import Badge from '../components/Badge.vue'

const step = ref(1), file = ref(null), lan = ref(null), err = ref(''), busy = ref(false), result = ref(null), history = ref([]), drag = ref(false)
let poll
const rep = computed(() => lan.value?.ket_qua)
const checking = computed(() => lan.value && ['QUEUED', 'CHECKING'].includes(lan.value.trang_thai))
async function loadHistory() { try { history.value = (await http.get('/lan-nhap/', { params: { page_size: 8 } })).data.results } catch { /* bỏ qua */ } }
onMounted(loadHistory); onBeforeUnmount(() => clearInterval(poll))
function pick(e) { file.value = (e.target?.files || e.dataTransfer?.files)[0]; drag.value = false }
async function upload() {
  err.value = ''; busy.value = true
  const fd = new FormData(); fd.append('file', file.value)
  try {
    lan.value = (await http.post('/lan-nhap/', fd)).data; step.value = 2
    poll = setInterval(async () => {
      lan.value = (await http.get(`/lan-nhap/${lan.value.id}/`)).data
      if (!checking.value) { clearInterval(poll); loadHistory() }
    }, 1500)
  } catch (e) { err.value = errText(e) } finally { busy.value = false }
}
async function commit() {
  busy.value = true; err.value = ''
  try { result.value = (await http.post(`/lan-nhap/${lan.value.id}/luu_nhap/`)).data.da_tao; step.value = 3; loadHistory() } catch (e) { err.value = errText(e) } finally { busy.value = false }
}
async function discard() { await http.post(`/lan-nhap/${lan.value.id}/huy/`); reset() }
function reset() { step.value = 1; file.value = null; lan.value = null; result.value = null; err.value = ''; loadHistory() }
const issues = (it) => [...(it.loi || []).map((x) => ({ ...x, c: 'err' })), ...(it.canh_bao || []).map((x) => ({ ...x, c: 'warn' }))]
const STEP = ['Chọn gói', 'Kiểm tra', 'Lưu nháp']
</script>
<template>
  <div class="row" style="margin-bottom:12px"><h1>Nhập dữ liệu</h1><span class="muted">Một cổng duy nhất: gói ZIP gồm metadata.xlsx và các file dữ liệu</span></div>
  <div class="row" style="margin-bottom:12px"><template v-for="(s, i) in STEP" :key="s"><span class="badge" :style="{ background: step > i ? 'var(--brand)' : '#8a949c' }">{{ i + 1 }}</span><b :style="{ color: step === i + 1 ? 'var(--text)' : 'var(--muted)' }">{{ s }}</b><span v-if="i < 2" class="muted">›</span></template></div>
  <div v-if="err" class="callout err">{{ err }}</div>

  <div v-if="step === 1" class="card">
    <label class="drop" :class="{ drag }" @dragover.prevent="drag = true" @dragleave="drag = false" @drop.prevent="pick">
      <input type="file" accept=".zip" hidden @change="pick" />
      <div style="font-size:28px">⇪</div><b>{{ file ? file.name : 'Kéo thả gói ZIP vào đây hoặc bấm để chọn' }}</b>
      <div class="small muted">{{ file ? fmtSize(file.size) : 'metadata.xlsx ở gốc gói · tối đa 2 GiB · 2000 tệp · không ZIP lồng nhau, không mật khẩu' }}</div></label>
    <div class="row" style="margin-top:12px"><button class="primary" :disabled="!file || busy" @click="upload">{{ busy ? 'Đang tải lên…' : 'Tải lên và kiểm tra' }}</button>
      <button @click="download('/mau-excel/', 'metadata_mau_chuan.xlsx')">Tải mẫu Excel chuẩn</button></div>
    <h3 style="margin-top:18px">Các lần nhập gần đây</h3>
    <div v-if="!history.length" class="muted">Chưa có lần nhập nào.</div>
    <table v-else><tbody><tr v-for="h in history" :key="h.id"><td>{{ h.ten_goi }}</td><td class="small muted">{{ h.created_at.slice(0, 16).replace('T', ' ') }}</td><td><span class="badge soft">{{ h.trang_thai }}</span></td>
      <td class="small">{{ h.tong ? `${h.tong.nguon} nguồn · ${h.tong.loi} lỗi · ${h.tong.canh_bao} cảnh báo` : '' }}</td></tr></tbody></table>
  </div>

  <div v-if="step === 2" class="card">
    <div v-if="checking" class="empty"><div class="skeleton" style="width:50%;margin:0 auto 10px"></div>Đang kiểm tra gói (giải nén, đọc Excel, nhận diện từng nguồn)…</div>
    <div v-else-if="lan.trang_thai === 'FAILED'" class="callout err"><b>Lỗi hệ thống khi kiểm tra.</b><pre>{{ lan.loi_he_thong }}</pre></div>
    <template v-else-if="rep">
      <div class="callout" :class="rep.tong.co_loi_chan ? 'err' : rep.tong.canh_bao ? 'warn' : 'ok'">
        <b>{{ rep.tong.co_loi_chan ? 'Còn lỗi chặn: chưa thể lưu nháp.' : 'Gói hợp lệ, sẵn sàng lưu nháp.' }}</b>
        {{ rep.tong.nguon }} nguồn · {{ rep.tong.loi }} lỗi · {{ rep.tong.canh_bao }} cảnh báo · {{ rep.goi.so_tep }} tệp</div>
      <div v-for="i in rep.loi_goi" :key="i.noi_dung" class="callout err">{{ i.noi_dung }}</div>
      <template v-for="[k, t] in [['du_an', 'Dự án'], ['khu_vuc', 'Khu vực'], ['dot', 'Đợt khảo sát']]" :key="k">
        <template v-if="rep[k].length"><h3>{{ t }}</h3>
          <div v-for="x in rep[k]" :key="x.ma" class="row small" style="margin:4px 0"><b>{{ x.ma }}</b><span>{{ x.ten }}</span><span v-if="x.moi" class="badge soft">sẽ tạo mới</span><span v-else class="badge soft">đã có</span>
            <span v-for="i in issues(x)" :key="i.noi_dung" :style="{ color: i.c === 'err' ? 'var(--gap)' : 'var(--stale)' }">● {{ i.noi_dung }}</span></div></template>
      </template>
      <h3>Nguồn dữ liệu</h3>
      <div style="overflow-x:auto"><table><thead><tr><th>Dòng</th><th>Nguồn</th><th>Nhận diện</th><th>Kết quả kiểm tra</th></tr></thead><tbody>
        <tr v-for="n in rep.nguon" :key="n.ma"><td class="num">{{ n.dong }}</td>
          <td><b>{{ n.ten }}</b><div class="small muted">{{ n.ma }} · phiên bản v{{ n.phien_ban_moi }}</div><Badge kind="loai" :value="n.loai" /> <Badge kind="vai_tro" :value="n.vai_tro" /></td>
          <td class="small"><template v-if="n.thong_tin">{{ n.thong_tin.so_doi_tuong?.toLocaleString('vi-VN') }} đối tượng<br />CRS {{ n.thong_tin.crs }}<br /><template v-if="n.thong_tin.z_min != null">Z {{ n.thong_tin.z_min }} → {{ n.thong_tin.z_max }}<br /></template>{{ n.tep.length }} tệp</template><span v-else class="muted">—</span></td>
          <td class="small"><span v-if="!issues(n).length" style="color:var(--ok)">✓ OK</span>
            <div v-for="i in issues(n)" :key="i.noi_dung" :style="{ color: i.c === 'err' ? 'var(--gap)' : 'var(--stale)' }">{{ i.c === 'err' ? '✕' : '⚠' }} {{ i.noi_dung }}</div></td></tr></tbody></table></div>
      <div v-if="rep.tep_khong_khai_bao.length" class="callout warn small"><b>Tệp trong gói nhưng không khai báo:</b> {{ rep.tep_khong_khai_bao.join(', ') }}</div>
      <div class="row" style="margin-top:12px"><button class="primary" :disabled="rep.tong.co_loi_chan || busy" @click="commit">Lưu hồ sơ nháp</button><button @click="discard">Hủy và nhập lại</button></div>
    </template>
  </div>

  <div v-if="step === 3" class="card">
    <div class="callout ok"><b>Đã lưu {{ result.phien_ban.length }} nguồn ở trạng thái NHÁP.</b> {{ result.dot }} đợt mới · {{ result.du_an }} dự án mới · {{ result.khu_vuc }} khu vực mới.</div>
    <p class="muted">Bước tiếp theo: bổ sung metadata còn thiếu rồi bấm <b>Gửi duyệt</b>. Người nhập không tự duyệt được.</p>
    <table><tbody><tr v-for="p in result.phien_ban" :key="p.id"><td><b>{{ p.nguon }}</b></td><td>phiên bản v{{ p.so_phien_ban }}</td></tr></tbody></table>
    <div class="row" style="margin-top:12px"><RouterLink to="/nguon?trang_thai=NHAP"><button class="primary">Xem các nguồn nháp</button></RouterLink><button @click="reset">Nhập gói khác</button></div>
  </div>
</template>
<style scoped>.drop{display:grid;gap:6px;place-items:center;text-align:center;border:2px dashed var(--border);border-radius:var(--radius);padding:36px 16px;cursor:pointer}.drop:hover,.drop.drag{border-color:var(--brand);background:var(--brand-soft)}</style>
