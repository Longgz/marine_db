<script setup>
import { onMounted, reactive, ref } from 'vue'
import { http, errText, fmtDate } from '../api'
import { useAuth } from '../stores/auth'

const auth = useAuth()
const tab = ref('dot'), dots = ref([]), das = ref([]), kvs = ref([]), msg = ref(''), editing = ref(null), form = reactive({}), loading = ref(true)
const L = (n) => auth.lookups?.lists[n] || []
const EMPTY = {
  dot: { ma: '', ten: '', du_an: '', khu_vuc: '', don_vi_thuc_hien: '', tau: '', thiet_bi: '', phuong_phap: 'MBES', ngay_bat_dau: '', ngay_ket_thuc: '', he_toa_do: 'EPSG:4326', moc_do_sau: 'CHUA_RO', cap_s44: 'CHUA_DG', tpu_ngang_m: null, tpu_dung_m: null, ghi_chu: '' },
  'du-an': { ma: '', ten: '', don_vi_chu_tri: '', nam: null, ghi_chu: '' }, 'khu-vuc': { ma: '', ten: '', vung_bien: '', ghi_chu: '' },
}
const URL = { dot: '/dot-khao-sat/', 'du-an': '/du-an/', 'khu-vuc': '/khu-vuc/' }
const canWrite = (t) => (t === 'dot' ? auth.isEditor : auth.isAdmin)
async function load() {
  loading.value = true
  try {
    await auth.loadLookups()
    ;[dots.value, das.value, kvs.value] = (await Promise.all([http.get(URL.dot), http.get(URL['du-an']), http.get(URL['khu-vuc'])])).map((r) => r.data)
  } catch (e) { msg.value = 'Lỗi: ' + errText(e) } finally { loading.value = false }
}
onMounted(load)
function openForm(row) { editing.value = row ? row.id : 0; Object.keys(form).forEach((k) => delete form[k]); Object.assign(form, structuredClone(row ? { ...row } : EMPTY[tab.value])) }
async function save() {
  msg.value = ''
  const body = { ...form }; delete body.ranh; delete body.co_ranh; delete body.so_nguon
  if (tab.value === 'dot') for (const k of ['tpu_ngang_m', 'tpu_dung_m']) if (body[k] === '' || body[k] == null) body[k] = null
  try {
    if (editing.value) await http.patch(`${URL[tab.value]}${editing.value}/`, body); else await http.post(URL[tab.value], body)
    editing.value = null; msg.value = 'Đã lưu.'; await load()
  } catch (e) { msg.value = 'Lỗi: ' + errText(e) }
}
async function remove(row) {
  if (!confirm(`Xóa "${row.ma}"?`)) return
  try { await http.delete(`${URL[tab.value]}${row.id}/`); msg.value = 'Đã xóa.'; await load() } catch (e) { msg.value = 'Lỗi: ' + errText(e) }
}
const switchTab = (t) => { tab.value = t; editing.value = null; msg.value = '' }
</script>
<template>
  <div class="row" style="margin-bottom:12px"><h1>Đợt khảo sát</h1><span class="muted">Đợt là xương sống: mọi nguồn dữ liệu đo đều thuộc về một đợt</span></div>
  <div class="tabs"><button :class="{ on: tab === 'dot' }" @click="switchTab('dot')">Đợt khảo sát</button><button :class="{ on: tab === 'du-an' }" @click="switchTab('du-an')">Dự án</button><button :class="{ on: tab === 'khu-vuc' }" @click="switchTab('khu-vuc')">Khu vực</button></div>
  <div v-if="msg" class="callout" :class="msg.startsWith('Lỗi') ? 'err' : 'ok'">{{ msg }}</div>
  <div class="card">
    <div class="row" style="margin-bottom:10px"><span class="grow muted small">{{ tab === 'dot' ? dots.length : tab === 'du-an' ? das.length : kvs.length }} bản ghi<template v-if="!canWrite(tab)"> · chỉ quản trị mới sửa danh mục này</template></span>
      <button v-if="canWrite(tab)" class="primary" @click="openForm()">+ Thêm</button></div>

    <div v-if="editing !== null" class="card" style="margin-bottom:12px;background:var(--bg)"><h2>{{ editing ? 'Sửa' : 'Thêm' }}</h2>
      <div class="form">
        <label class="field">Mã<input v-model="form.ma" :disabled="!!editing" placeholder="VD SV2025_001" /></label>
        <label class="field">Tên<input v-model="form.ten" /></label>
        <template v-if="tab === 'dot'">
          <label class="field">Dự án<select v-model="form.du_an"><option value="">—</option><option v-for="x in das" :key="x.id" :value="x.id">{{ x.ma }}</option></select></label>
          <label class="field">Khu vực<select v-model="form.khu_vuc"><option value="">—</option><option v-for="x in kvs" :key="x.id" :value="x.id">{{ x.ma }}</option></select></label>
          <label class="field">Đơn vị thực hiện<input v-model="form.don_vi_thuc_hien" /></label><label class="field">Tàu<input v-model="form.tau" /></label>
          <label class="field">Thiết bị<input v-model="form.thiet_bi" /></label>
          <label class="field">Phương pháp<select v-model="form.phuong_phap"><option v-for="x in L('PHUONG_PHAP')" :key="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Ngày bắt đầu<input type="date" v-model="form.ngay_bat_dau" /></label><label class="field">Ngày kết thúc<input type="date" v-model="form.ngay_ket_thuc" /></label>
          <label class="field">Hệ tọa độ<select v-model="form.he_toa_do"><option v-for="x in L('HE_TOA_DO')" :key="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Mốc độ sâu<select v-model="form.moc_do_sau"><option v-for="x in L('MOC_DO_SAU')" :key="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Cấp S-44<select v-model="form.cap_s44"><option v-for="x in L('CAP_S44')" :key="x.ma">{{ x.ma }}</option></select></label>
          <label class="field">Độ không đảm bảo ngang (m)<input type="number" step="any" v-model.number="form.tpu_ngang_m" /></label><label class="field">Độ không đảm bảo độ sâu (m)<input type="number" step="any" v-model.number="form.tpu_dung_m" /></label>
        </template>
        <template v-if="tab === 'du-an'"><label class="field">Đơn vị chủ trì<input v-model="form.don_vi_chu_tri" /></label><label class="field">Năm<input type="number" v-model.number="form.nam" /></label></template>
        <template v-if="tab === 'khu-vuc'"><label class="field">Vùng biển<input v-model="form.vung_bien" /></label></template>
        <label class="field" style="grid-column:1/-1">Ghi chú<input v-model="form.ghi_chu" /></label></div>
      <div class="row" style="margin-top:10px"><button class="primary" @click="save">Lưu</button><button @click="editing = null">Hủy</button>
        <span v-if="tab === 'khu-vuc'" class="small muted">Ranh khu vực được vẽ trên màn hình Bản đồ (quản trị).</span></div></div>

    <div v-if="loading" class="skeleton"></div>
    <div v-else style="overflow-x:auto">
      <table v-if="tab === 'dot'"><thead><tr><th>Mã / tên</th><th>Dự án · Khu vực</th><th>Thời gian</th><th>Tàu / thiết bị</th><th>Mốc · S-44</th><th class="right">Nguồn</th><th></th></tr></thead>
        <tbody><tr v-for="r in dots" :key="r.id"><td><b>{{ r.ma }}</b><div class="small muted">{{ r.ten }}</div></td><td class="small">{{ r.du_an_ma }}<br />{{ r.khu_vuc_ma }}</td>
          <td class="num small">{{ fmtDate(r.ngay_bat_dau) }}<br />→ {{ fmtDate(r.ngay_ket_thuc) }}</td><td class="small">{{ r.tau }}<br />{{ r.thiet_bi }} ({{ r.phuong_phap }})</td><td class="small">{{ r.moc_do_sau }}<br />{{ r.cap_s44 }}</td><td class="right num">{{ r.so_nguon }}</td>
          <td class="right"><template v-if="canWrite('dot')"><button class="small" @click="openForm(r)">Sửa</button> <button class="small danger" :disabled="r.so_nguon > 0" :title="r.so_nguon ? 'Đợt đang có nguồn' : ''" @click="remove(r)">Xóa</button></template></td></tr></tbody></table>
      <table v-else-if="tab === 'du-an'"><thead><tr><th>Mã</th><th>Tên</th><th>Đơn vị chủ trì</th><th>Năm</th><th></th></tr></thead>
        <tbody><tr v-for="r in das" :key="r.id"><td><b>{{ r.ma }}</b></td><td>{{ r.ten }}</td><td>{{ r.don_vi_chu_tri }}</td><td class="num">{{ r.nam || '—' }}</td><td class="right"><template v-if="auth.isAdmin"><button class="small" @click="openForm(r)">Sửa</button> <button class="small danger" @click="remove(r)">Xóa</button></template></td></tr></tbody></table>
      <table v-else><thead><tr><th>Mã</th><th>Tên</th><th>Vùng biển</th><th>Ranh</th><th></th></tr></thead>
        <tbody><tr v-for="r in kvs" :key="r.id"><td><b>{{ r.ma }}</b></td><td>{{ r.ten }}</td><td>{{ r.vung_bien || '—' }}</td><td>{{ r.co_ranh ? '✓ đã vẽ' : 'chưa vẽ' }}</td><td class="right"><template v-if="auth.isAdmin"><button class="small" @click="openForm(r)">Sửa</button> <button class="small danger" @click="remove(r)">Xóa</button></template></td></tr></tbody></table>
    </div>
  </div>
</template>
