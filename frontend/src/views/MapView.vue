<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { http, errText, fmtDate, fmtNum } from '../api'
import { useAuth } from '../stores/auth'
import Badge from '../components/Badge.vue'

const auth = useAuth()
const el = ref(null)
let map
const BASEMAP = import.meta.env.VITE_BASEMAP_TILES?.trim()
const OSM_TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const basemap = ref(BASEMAP === OSM_TILES ? 'osm' : BASEMAP ? 'custom' : 'none')
const mapReady = ref(false), basemapError = ref('')
const style = { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e8eef2' } }] }

function applyBasemap() {
  if (!mapReady.value) return
  basemapError.value = ''
  // Chỉ thay lớp nền, giữ nguyên footprint, vùng vẽ và kết quả tra cứu.
  if (map.getLayer('base')) map.removeLayer('base')
  if (map.getSource('base')) map.removeSource('base')
  if (basemap.value === 'none') return
  const osm = basemap.value === 'osm'
  map.addSource('base', {
    type: 'raster', tiles: [osm ? OSM_TILES : BASEMAP], tileSize: 256,
    ...(osm ? { maxzoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors' } : {}),
  })
  map.addLayer({ id: 'base', type: 'raster', source: 'base', paint: { 'raster-opacity': 0.75 } }, 'fp-fill')
}
watch(basemap, applyBasemap)

const fc = (features = []) => ({ type: 'FeatureCollection', features })
const state = reactive({ drawing: false, pts: [], result: null, gaps: null, err: '', busy: false, picked: [], mode: 'loai', gomNhap: false, kv: '', note: '' })
const roles = reactive({ DO_TRUC_TIEP: true, KHAI_BAO: true, THAM_CHIEU: true, DOI_TUONG: true })
const kvs = ref([]), features = ref([])

const COLOR = {
  loai: ['match', ['get', 'loai'], 'ENC', '#d9480f', 'TIF', '#1971c2', 'TIN', '#2f9e44', 'SHP', '#9c36b5', 'XYZ', '#0b7285', '#888'],
  tuoi: ['case', ['==', ['get', 'tuoi_nam'], null], '#8a949c', ['step', ['get', 'tuoi_nam'], '#2b8a3e', 2, '#74b816', 5, '#f08c00', 10, '#e03131']],
  tin_cay: ['match', ['get', 'cap_s44'], 'EXCLUSIVE', '#1b7f5c', 'SPECIAL', '#1b7f5c', 'ORDER_1A', '#4fa37f', 'ORDER_1B', '#d6b02f', 'ORDER_2', '#e8833a', '#8a949c'],
}
const LEGEND = {
  loai: [['ENC', '#d9480f'], ['TIF', '#1971c2'], ['TIN', '#2f9e44'], ['SHP', '#9c36b5'], ['XYZ', '#0b7285']],
  tuoi: [['≤ 2 năm', '#2b8a3e'], ['2–5', '#74b816'], ['5–10', '#f08c00'], ['> 10', '#e03131'], ['không rõ', '#8a949c']],
  tin_cay: [['Special', '#1b7f5c'], ['Order 1a', '#4fa37f'], ['Order 1b', '#d6b02f'], ['Order 2', '#e8833a'], ['Chưa đánh giá', '#8a949c']],
}

function sphArea(c) {   // diện tích đa giác cầu (km²), chỉ để hiện nhanh khi đang vẽ
  const r = (x) => (x * Math.PI) / 180; let s = 0
  for (let i = 0; i < c.length; i++) { const a = c[i], b = c[(i + 1) % c.length]; s += r(b[0] - a[0]) * (2 + Math.sin(r(a[1])) + Math.sin(r(b[1]))) }
  return Math.abs((s * 6371.0088 ** 2) / 2)
}
const live = computed(() => (state.pts.length >= 3 ? sphArea(state.pts) : 0))
const ring = () => [...state.pts, state.pts[0]]

function roleFilter() { return ['in', ['get', 'vai_tro'], ['literal', Object.keys(roles).filter((k) => roles[k])]] }
function applyStyle() {
  if (!map?.getLayer('fp-fill')) return
  map.setPaintProperty('fp-fill', 'fill-color', COLOR[state.mode]); map.setPaintProperty('fp-line', 'line-color', COLOR[state.mode]); map.setPaintProperty('fp-draft', 'line-color', COLOR[state.mode])
  map.setFilter('fp-fill', roleFilter())
  map.setFilter('fp-line', ['all', roleFilter(), ['==', ['get', 'trang_thai'], 'DA_DUYET']])
  map.setFilter('fp-draft', ['all', roleFilter(), ['!=', ['get', 'trang_thai'], 'DA_DUYET']])
}
function refresh() {
  if (!map?.getSource('fp')) return
  map.getSource('fp').setData(fc(features.value))
  const p = state.pts, f = []
  if (state.drawing && p.length >= 2) f.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: p } })
  if (!state.drawing && p.length >= 3) f.push({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring()] } })
  p.forEach((c) => f.push({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: c } }))
  map.getSource('draw').setData(fc(f))
  const o = []
  const add = (g, kind) => g && o.push({ type: 'Feature', properties: { kind }, geometry: g })
  if (state.result) add(state.result.chua_do, 'chua_do')
  if (state.gaps) { add(state.gaps.trong, 'trong'); add(state.gaps.cu, 'cu') }
  map.getSource('overlay').setData(fc(o))
}
watch(() => [state.mode, { ...roles }], applyStyle, { deep: true })
watch(() => [state.pts.length, state.drawing, state.result, state.gaps, features.value], refresh, { deep: true })

async function loadFootprints() {
  const data = (await http.get('/ban-do/footprints/')).data
  features.value = data.features
  const xs = [], ys = []
  const walk = (c) => (typeof c[0] === 'number' ? (xs.push(c[0]), ys.push(c[1])) : c.forEach(walk))
  data.features.forEach((f) => walk(f.geometry.coordinates))
  if (xs.length) map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 80, maxZoom: 15, duration: 0 })
}
onMounted(async () => {
  await auth.loadLookups()
  if (auth.isAdmin) kvs.value = (await http.get('/khu-vuc/')).data
  map = new maplibregl.Map({ container: el.value, style, center: [107, 10], zoom: 6, attributionControl: false })
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), 'top-right')
  map.addControl(new maplibregl.ScaleControl({ unit: 'nautical' }), 'bottom-right')
  map.addControl(new maplibregl.AttributionControl({ compact: false }), 'bottom-right')
  map.on('error', (e) => {
    if (e.sourceId === 'base' && basemap.value !== 'none') basemapError.value = 'Không tải được nền bản đồ. Kiểm tra kết nối hoặc chọn Không nền để tiếp tục.'
  })
  map.on('load', async () => {
    ;['fp', 'draw', 'overlay'].forEach((id) => map.addSource(id, { type: 'geojson', data: fc() }))
    map.addLayer({ id: 'fp-fill', type: 'fill', source: 'fp', paint: { 'fill-color': '#888', 'fill-opacity': 0.14 } })
    map.addLayer({ id: 'fp-line', type: 'line', source: 'fp', paint: { 'line-color': '#888', 'line-width': 1.6 } })
    map.addLayer({ id: 'fp-draft', type: 'line', source: 'fp', paint: { 'line-color': '#888', 'line-width': 1.6, 'line-dasharray': [3, 2] } })
    map.addLayer({ id: 'ov-fill', type: 'fill', source: 'overlay', paint: { 'fill-color': ['match', ['get', 'kind'], 'cu', '#f08c00', '#e03131'], 'fill-opacity': 0.38 } })
    map.addLayer({ id: 'ov-line', type: 'line', source: 'overlay', paint: { 'line-color': ['match', ['get', 'kind'], 'cu', '#f08c00', '#e03131'], 'line-width': 1, 'line-dasharray': [2, 2] } })
    map.addLayer({ id: 'draw-fill', type: 'fill', source: 'draw', filter: ['==', '$type', 'Polygon'], paint: { 'fill-color': '#0f766e', 'fill-opacity': 0.12 } })
    map.addLayer({ id: 'draw-line', type: 'line', source: 'draw', filter: ['!=', '$type', 'Point'], paint: { 'line-color': '#0f766e', 'line-width': 2.5, 'line-dasharray': [3, 2] } })
    map.addLayer({ id: 'draw-pt', type: 'circle', source: 'draw', filter: ['==', '$type', 'Point'], paint: { 'circle-radius': 4, 'circle-color': '#0f766e' } })
    mapReady.value = true
    applyBasemap()
    applyStyle()
    try { await loadFootprints() } catch (e) { state.err = errText(e) }
    refresh()
  })
  map.on('click', (e) => {
    if (state.drawing) { state.pts.push([e.lngLat.lng, e.lngLat.lat]); return }
    const seen = new Set()
    state.picked = map.queryRenderedFeatures(e.point, { layers: ['fp-fill'] }).map((f) => f.properties).filter((p) => !seen.has(p.id) && seen.add(p.id))
  })
  map.on('dblclick', () => { if (state.drawing) { state.pts.pop(); finish() } })   // 2 click trước đã thêm 2 đỉnh trùng nhau
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); map?.remove() })
function onKey(e) {
  if (!state.drawing) return
  if (e.key === 'Escape') clear()
  else if (e.key === 'Enter') finish()
  else if (e.key === 'Backspace' && state.pts.length) { state.pts.pop(); e.preventDefault() }
}
watch(() => state.drawing, (d) => { if (!map) return; d ? map.doubleClickZoom.disable() : map.doubleClickZoom.enable(); map.getCanvas().style.cursor = d ? 'crosshair' : '' })

function start() { clear(); state.drawing = true }
function clear() { state.drawing = false; state.pts = []; state.result = null; state.err = ''; state.note = '' }
async function finish() {
  if (!state.drawing) return
  state.drawing = false
  if (state.pts.length < 3) { state.pts = []; return }
  state.busy = true; state.err = ''
  try { state.result = (await http.post('/tra-cuu/vung/', { geometry: { type: 'Polygon', coordinates: [ring()] }, gom_nhap: state.gomNhap })).data }
  catch (e) { state.err = errText(e) } finally { state.busy = false }
}
async function toggleGaps() {
  if (state.gaps) { state.gaps = null; return }
  state.err = ''
  try { state.gaps = (await http.get('/tra-cuu/khoang-trong/')).data } catch (e) { state.err = errText(e) }
}
async function assignBoundary() {
  try { await http.patch(`/khu-vuc/${state.kv}/`, { ranh: { type: 'Polygon', coordinates: [ring()] } }); state.note = 'Đã gán làm ranh khu vực.'; if (state.gaps) state.gaps = (await http.get('/tra-cuu/khoang-trong/')).data }
  catch (e) { state.err = errText(e) }
}
const r = computed(() => state.result)
const EQUIP = { MBES: 'đa tia', SBES: 'đơn tia', LIDAR: 'LiDAR', SSS: 'side scan', KHAC: 'khác' }
</script>

<template>
  <div class="wrap">
    <div class="mapcol">
      <div ref="el" class="map"></div>
      <div class="tools card">
        <button class="primary" :class="{ on: state.drawing }" @click="start">✎ Vẽ vùng</button>
        <button :disabled="!state.drawing" @click="finish">Hoàn tất</button>
        <button :disabled="!state.drawing && !state.pts.length" @click="clear">Xóa vùng</button>
        <span v-if="live" class="num"><b>{{ fmtNum(live, 2) }} km²</b></span>
        <span class="sep"></span>
        <select v-model="basemap" aria-label="Nền bản đồ" :disabled="!mapReady">
          <option value="none">Không nền (offline)</option>
          <option value="osm">OpenStreetMap (online)</option>
          <option v-if="BASEMAP && BASEMAP !== OSM_TILES" value="custom">Nền đã cấu hình</option>
        </select>
        <select v-model="state.mode" aria-label="Tô màu theo"><option value="loai">Tô theo loại</option><option value="tuoi">Tô theo tuổi dữ liệu</option><option value="tin_cay">Tô theo cấp S-44</option></select>
        <button :class="{ on: state.gaps }" @click="toggleGaps">Khoảng trống / cũ</button>
      </div>
      <div v-if="state.drawing" class="hint card small">Bấm để thêm đỉnh · bấm đúp hoặc Enter để kết thúc · Backspace bỏ đỉnh cuối · Esc hủy</div>
      <div class="legend card small">
        <div class="row" style="gap:10px"><label v-for="[k, l] in [['DO_TRUC_TIEP', 'Đo trực tiếp'], ['KHAI_BAO', 'Khai báo'], ['THAM_CHIEU', 'Tham chiếu'], ['DOI_TUONG', 'Đối tượng']]" :key="k"><input type="checkbox" v-model="roles[k]" /> {{ l }}</label></div>
        <div class="row" style="gap:8px;margin-top:4px"><span v-for="[l, c] in LEGEND[state.mode]" :key="l"><i class="sw" :style="{ background: c }"></i>{{ l }}</span></div>
        <div class="muted" style="margin-top:4px">Nét liền = đã duyệt · nét đứt = bản nháp / chờ duyệt<template v-if="state.gaps"> · <i class="sw" style="background:#e03131"></i>chưa đo <i class="sw" style="background:#f08c00"></i>cũ / chưa đủ tin cậy</template></div>
        <div v-if="basemap === 'none'" class="muted">Không nền · có thể chọn OpenStreetMap khi có Internet.</div>
        <div v-else-if="basemap === 'osm'" class="muted">OpenStreetMap · nền tham khảo, không dùng để dẫn đường hàng hải.</div>
        <div v-if="basemapError" role="status" class="basemap-error">{{ basemapError }}</div>
      </div>
    </div>

    <aside class="drawer">
      <div v-if="state.err" class="callout err">{{ state.err }}</div>
      <div v-if="state.gaps" class="callout warn small"><b>Khu vực quan tâm:</b> {{ fmtNum(state.gaps.aoi_km2, 2) }} km² · chưa đo <b>{{ fmtNum(state.gaps.trong_km2, 2) }}</b> km² · cũ / chưa đủ tin cậy <b>{{ fmtNum(state.gaps.cu_km2, 2) }}</b> km² (ngưỡng {{ state.gaps.nguong_nam }} năm)</div>

      <template v-if="!r && !state.busy">
        <h2>Tra cứu theo vùng</h2><p class="muted">Bấm <b>Vẽ vùng</b>, chọn các đỉnh trên bản đồ rồi bấm đúp. Hệ thống sẽ trả lời ba câu hỏi: đã đo chưa, nguồn gốc ở đâu, có cần khảo sát lại không.</p>
        <label v-if="auth.isReviewer || auth.isEditor" class="row small"><input type="checkbox" v-model="state.gomNhap" /> Gồm cả bản nháp / chờ duyệt (chỉ để xem trước)</label>
        <template v-if="state.picked.length"><h3>Tại điểm vừa bấm</h3>
          <div v-for="p in state.picked" :key="p.id" class="pick"><Badge kind="loai" :value="p.loai" /> <Badge kind="vai_tro" :value="p.vai_tro" /> <RouterLink :to="`/nguon/${p.id}`">{{ p.ten }}</RouterLink>
            <div class="small muted">{{ p.ma }} · {{ fmtDate(p.ngay_do) }}</div></div></template>
      </template>
      <div v-if="state.busy" class="grid"><div class="skeleton" v-for="i in 4" :key="i"></div></div>

      <template v-if="r">
        <h2>Kết quả vùng vẽ</h2>
        <div class="small muted">Diện tích <b>{{ fmtNum(r.dien_tich_km2, 3) }} km²</b></div>
        <div class="bar" style="margin:6px 0"><i :style="{ width: Math.min(100, 100 - r.bang_chung.chua_do_pct) + '%' }"></i></div>
        <div class="small">Đã đo <b>{{ fmtNum(r.bang_chung.da_do_km2, 3) }}</b> km² · chưa đo <b :style="{ color: r.bang_chung.chua_do_pct > 5 ? 'var(--gap)' : '' }">{{ fmtNum(r.bang_chung.chua_do_km2, 3) }}</b> km² ({{ r.bang_chung.chua_do_pct }}%)
          <template v-if="r.bang_chung.chi_khai_bao_km2 > 0"> · chỉ khai báo {{ fmtNum(r.bang_chung.chi_khai_bao_km2, 3) }}</template><template v-if="r.bang_chung.chi_tham_chieu_km2 > 0"> · chỉ tham chiếu {{ fmtNum(r.bang_chung.chi_tham_chieu_km2, 3) }}</template></div>

        <h3>1. Đã đo chưa, bao giờ, bằng gì, tin cậy đến đâu?</h3>
        <div v-if="!r.cau_1.da_do" class="callout err"><b>Khoảng trống khảo sát:</b> chưa có số liệu đo trực tiếp (đã duyệt) trong vùng này.<div v-if="r.cau_1.ghi_chu" class="small">{{ r.cau_1.ghi_chu }}</div></div>
        <div v-else class="callout ok">Đã đo. Lần đo mới nhất <b>{{ fmtDate(r.cau_1.moi_nhat) }}</b> bằng <b>{{ EQUIP[r.cau_1.phuong_phap] || '—' }}</b> ({{ r.cau_1.thiet_bi }}).
          <div class="small">Phương pháp trong vùng: {{ r.cau_1.phuong_phap_tat_ca.map((x) => EQUIP[x] || x).join(', ') }} · cấp S-44 tốt nhất <Badge kind="s44" :value="r.cau_1.cap_s44_tot_nhat" /> <Badge v-if="r.cau_1.catzoc_tot_nhat" kind="zoc" :value="r.cau_1.catzoc_tot_nhat" /></div></div>

        <h3>2. Dữ liệu gốc ở đâu, đợt khảo sát nào? ({{ r.nguon.length }})</h3>
        <div v-if="!r.nguon.length" class="muted small">Không có nguồn nào.</div>
        <div v-for="n in r.nguon" :key="n.phien_ban_id" class="pick">
          <div><Badge kind="loai" :value="n.loai" /> <Badge kind="vai_tro" :value="n.vai_tro" /> <Badge v-if="n.trang_thai !== 'DA_DUYET'" kind="trang_thai" :value="n.trang_thai" /> <RouterLink :to="`/nguon/${n.nguon_id}`"><b>{{ n.ten }}</b></RouterLink></div>
          <div class="small muted">Đo {{ fmtDate(n.ngay_do) }}<template v-if="n.tuoi_nam != null"> ({{ n.tuoi_nam }} năm)</template> · {{ n.moc_do_sau || '—' }} · <Badge v-if="n.vai_tro === 'DO_TRUC_TIEP'" kind="s44" :value="n.cap_s44" /><Badge v-if="n.catzoc" kind="zoc" :value="n.catzoc" /></div>
          <div class="small muted">Đợt: {{ n.dot ? `${n.dot.ma} · ${n.dot.tau} · ${n.dot.thiet_bi}` : '—' }}</div>
          <div class="small muted">Tệp: {{ n.tep_chinh || '—' }}</div>
          <div class="small">Phủ <b>{{ fmtNum(n.dien_tich_phu_km2, 3) }}</b> km² ({{ n.ty_le_vung_ve }}% vùng vẽ)</div>
          <div v-for="x in n.ly_do_khong_du_tot" :key="x" class="small" style="color:var(--stale)">⚠ {{ x }}</div>
        </div>

        <h3>3. Có cần khảo sát lại không?</h3>
        <div v-if="r.cau_3.can_khao_sat_lai" class="callout err"><b>Cần khảo sát lại.</b><ul style="margin:4px 0 0 18px;padding:0"><li v-for="x in r.cau_3.ly_do" :key="x">{{ x }}</li></ul></div>
        <div v-else class="callout ok"><b>Không cần.</b> Số liệu đo đủ mới (≤ {{ r.cau_3.nguong_nam }} năm) và đủ tin cậy.</div>

        <div v-if="auth.isAdmin" class="card" style="margin-top:12px;background:var(--bg)"><div class="small"><b>Quản trị:</b> gán vùng vừa vẽ làm ranh khu vực quan tâm</div>
          <div class="row" style="margin-top:6px"><select v-model="state.kv" class="grow"><option value="">Chọn khu vực…</option><option v-for="k in kvs" :key="k.id" :value="k.id">{{ k.ma }} · {{ k.ten }}</option></select><button :disabled="!state.kv" @click="assignBoundary">Gán ranh</button></div>
          <div v-if="state.note" class="small" style="color:var(--ok);margin-top:4px">{{ state.note }}</div></div>
        <div class="row" style="margin-top:12px"><button @click="clear">Xóa vùng</button></div>
      </template>
    </aside>
  </div>
</template>

<style scoped>
.wrap { display:grid; grid-template-columns:1fr 400px; height:100% } .mapcol { position:relative; min-width:0 } .map { position:absolute; inset:0 }
.tools { position:absolute; top:12px; left:12px; right:60px; display:flex; gap:8px; align-items:center; flex-wrap:wrap; padding:8px 10px; z-index:2 } .tools .sep { flex:1 }
.tools button.on { outline:2px solid var(--brand) }
.hint { position:absolute; top:70px; left:12px; padding:6px 10px; z-index:2; background:var(--brand); color:var(--brand-ink); border-color:var(--brand) }
.legend { position:absolute; left:12px; bottom:64px; padding:8px 10px; z-index:2; max-width:min(520px, calc(100% - 24px)); box-sizing:border-box } .legend label { display:flex; gap:4px; align-items:center }
.basemap-error { color:var(--stale); margin-top:4px }
.sw { display:inline-block; width:12px; height:12px; border-radius:2px; margin-right:4px; vertical-align:-2px; opacity:.85 }
.drawer { background:var(--surface); border-left:1px solid var(--border); overflow:auto; padding:16px }
.pick { border:1px solid var(--border); border-radius:6px; padding:8px; margin-bottom:8px }
@media (max-width: 900px) { .wrap { grid-template-columns:1fr; grid-template-rows:55% 45% } .drawer { border-left:0; border-top:1px solid var(--border) } }
</style>
