<script setup>
import { onMounted, ref, computed } from 'vue'
import { RouterLink } from 'vue-router'
import { http, fmtNum, errText } from '../api'
import Badge from '../components/Badge.vue'

const d = ref(null), err = ref('')
onMounted(async () => { try { d.value = (await http.get('/tong-quan/')).data } catch (e) { err.value = errText(e) } })
const maxYear = computed(() => Math.max(1, ...(d.value?.theo_nam || []).map((x) => x[1])))
const TODO = { CHO_DUYET: 'Chờ duyệt', THIEU_METADATA: 'Thiếu metadata' }
</script>
<template>
  <div class="row" style="margin-bottom:14px"><h1>Tổng quan</h1><span class="muted">Theo dõi chất lượng danh mục dữ liệu đo đạc</span></div>
  <div v-if="err" class="callout err">{{ err }}</div>
  <div v-else-if="!d" class="grid kpis"><div v-for="i in 6" :key="i" class="card"><div class="skeleton"></div></div></div>
  <template v-else>
    <div class="grid kpis">
      <div class="card kpi"><b>{{ d.nguon_da_duyet }}</b><span>Nguồn đã duyệt</span></div>
      <div class="card kpi"><b>{{ d.cho_duyet }}</b><span>Chờ duyệt</span></div>
      <div class="card kpi"><b style="color:var(--stale)">{{ d.thieu_metadata }}</b><span>Nháp còn thiếu metadata</span></div>
      <div class="card kpi"><b>{{ d.nguon_cu }}</b><span>Nguồn đo cũ hơn {{ d.nguong_nam }} năm</span></div>
      <div class="card kpi"><b>{{ fmtNum(d.dien_tich_da_do_km2, 2) }}</b><span>km² đã đo (đo trực tiếp, đã duyệt)</span></div>
      <div class="card kpi"><b>{{ d.khu_vuc_co_du_lieu_pct == null ? '—' : d.khu_vuc_co_du_lieu_pct + '%' }}</b>
        <span>{{ d.khoang_trong ? `Khu vực quan tâm có số liệu đo (trống ${fmtNum(d.khoang_trong.trong_km2, 2)} km²)` : 'Chưa vẽ ranh khu vực quan tâm' }}</span></div>
    </div>
    <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin-top:12px">
      <div class="card"><h2>Nguồn đã duyệt theo năm đo</h2>
        <div v-if="!d.theo_nam.length" class="empty">Chưa có nguồn nào được duyệt.</div>
        <div v-for="[y, n] in d.theo_nam" :key="y" class="row" style="margin:6px 0"><span class="num" style="width:44px">{{ y }}</span>
          <div class="bar grow"><i :style="{ width: (n / maxYear) * 100 + '%' }"></i></div><b class="num">{{ n }}</b></div>
        <h3>Theo loại</h3><div class="row"><span v-for="(n, k) in d.theo_loai" :key="k"><Badge kind="loai" :value="k" /> {{ n }}</span></div>
        <h3>Cấp S-44 (nguồn đo)</h3><div class="row"><span v-for="(n, k) in d.theo_cap_s44" :key="k"><Badge kind="s44" :value="k" /> {{ n }}</span></div>
      </div>
      <div class="card"><h2>Việc cần xử lý</h2>
        <div v-if="!d.viec_can_xu_ly.length" class="empty">Không có việc tồn đọng.</div>
        <table v-else><tbody>
          <tr v-for="t in d.viec_can_xu_ly" :key="t.phien_ban_id + t.loai"><td style="width:110px"><span class="badge soft">{{ TODO[t.loai] }}</span></td>
            <td><RouterLink :to="`/nguon/${t.nguon_id}`">{{ t.ten }}</RouterLink><div class="small muted">{{ t.ma }}<template v-if="t.thieu"> · {{ t.thieu.join(' ') }}</template></div></td></tr>
        </tbody></table>
      </div>
    </div>
    <p class="muted small" style="margin-top:12px">Lưu ý: vùng bao (footprint) không chứng minh vùng đã khảo sát. Chỉ số liệu <b>đo trực tiếp</b> mới được tính là "đã đo"; ENC, đối tượng chuyên đề và ranh khai báo chỉ hiển thị riêng.</p>
  </template>
</template>
