<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { http, errText, fmtDate, download } from '../api'
import { useAuth } from '../stores/auth'
import Badge from '../components/Badge.vue'

const auth = useAuth(), router = useRouter(), route = useRoute()
const f = reactive({ q: '', loai: '', vai_tro: '', trang_thai: route.query.trang_thai || '', thieu: '' })
const data = ref({ results: [], count: 0 }), page = ref(1), loading = ref(true), err = ref('')
let timer
async function load() {
  loading.value = true; err.value = ''
  try { data.value = (await http.get('/nguon/', { params: { ...f, page: page.value, page_size: 25 } })).data } catch (e) { err.value = errText(e) } finally { loading.value = false }
}
watch(f, () => { clearTimeout(timer); timer = setTimeout(() => { page.value = 1; load() }, 300) })
watch(page, load)
onMounted(async () => { await auth.loadLookups(); await load() })
const exp = (fmt) => download(`/nguon/export/?dinh_dang=${fmt}&` + new URLSearchParams(Object.entries(f).filter(([, v]) => v)), `danh-muc-nguon.${fmt === 'csv' ? 'csv' : 'geojson'}`)
const pages = () => Math.max(1, Math.ceil(data.value.count / 25))
</script>
<template>
  <div class="row" style="margin-bottom:12px"><h1>Nguồn dữ liệu</h1><span class="muted">{{ data.count }} nguồn</span><span class="grow"></span>
    <button @click="exp('geojson')">Xuất GeoJSON</button><button @click="exp('csv')">Xuất CSV</button></div>
  <div class="card">
    <div class="row" style="margin-bottom:10px">
      <input v-model="f.q" placeholder="Tìm theo tên hoặc mã…" class="grow" style="min-width:200px" aria-label="Tìm nguồn" />
      <select v-model="f.loai" aria-label="Loại"><option value="">Tất cả loại</option><option v-for="x in auth.lookups?.lists.LOAI_NGUON" :key="x.ma">{{ x.ma }}</option></select>
      <select v-model="f.vai_tro" aria-label="Vai trò"><option value="">Mọi vai trò</option><option v-for="x in auth.lookups?.lists.VAI_TRO" :key="x.ma" :value="x.ma">{{ x.ma }}</option></select>
      <select v-model="f.trang_thai" aria-label="Trạng thái"><option value="">Đang hoạt động</option><option v-for="x in auth.lookups?.trang_thai" :key="x.ma" :value="x.ma">{{ x.mo_ta }}</option></select>
      <label class="row small"><input type="checkbox" v-model="f.thieu" true-value="1" false-value="" /> Chỉ nháp thiếu metadata</label>
    </div>
    <div v-if="err" class="callout err">{{ err }}</div>
    <div v-else-if="loading" class="grid"><div v-for="i in 5" :key="i" class="skeleton"></div></div>
    <div v-else-if="!data.results.length" class="empty">Không có nguồn nào khớp bộ lọc.<br /><span class="small">Nếu bạn là chuyên viên, vào mục Nhập dữ liệu để thêm gói mới.</span></div>
    <div v-else style="overflow-x:auto"><table>
      <thead><tr><th>Loại</th><th>Tên / mã</th><th>Vai trò</th><th>Đợt</th><th>Ngày đo</th><th>S-44 / CATZOC</th><th>Trạng thái</th></tr></thead>
      <tbody><tr v-for="r in data.results" :key="r.id" class="click" tabindex="0" @click="router.push(`/nguon/${r.id}`)" @keydown.enter="router.push(`/nguon/${r.id}`)">
        <td><Badge kind="loai" :value="r.loai" /></td>
        <td><b>{{ r.ten }}</b><div class="small muted">{{ r.ma }} · v{{ r.so_phien_ban }}</div></td>
        <td><Badge kind="vai_tro" :value="r.vai_tro" /></td><td class="small">{{ r.dot?.ma || '—' }}</td>
        <td class="num">{{ fmtDate(r.ngay_do) }}<div v-if="r.tuoi_nam != null" class="small muted">{{ r.tuoi_nam }} năm</div></td>
        <td><Badge v-if="r.vai_tro === 'DO_TRUC_TIEP'" kind="s44" :value="r.cap_s44" /> <Badge v-if="r.catzoc" kind="zoc" :value="r.catzoc" /></td>
        <td><Badge kind="trang_thai" :value="r.trang_thai" /><div v-if="r.thieu.length" class="small" style="color:var(--stale)">Thiếu {{ r.thieu.length }} mục</div></td>
      </tr></tbody></table></div>
    <div class="row" style="margin-top:10px;justify-content:flex-end" v-if="data.count > 25">
      <button :disabled="page <= 1" @click="page--">‹ Trước</button><span class="small muted">Trang {{ page }} / {{ pages() }}</span><button :disabled="page >= pages()" @click="page++">Sau ›</button></div>
  </div>
</template>
