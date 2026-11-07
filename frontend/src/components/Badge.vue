<script setup>
const props = defineProps({ kind: String, value: String })
const TRANG_THAI = { NHAP: ['Nháp', '#64748b'], CHO_DUYET: ['Chờ duyệt', '#f08c00'], DA_DUYET: ['Đã duyệt', '#2b8a3e'], THAY_THE: ['Thay thế', '#8a949c'], LUU_TRU: ['Lưu trữ', '#495057'] }
const VAI_TRO = { DO_TRUC_TIEP: ['Đo trực tiếp', '#0f766e'], KHAI_BAO: ['Khai báo', '#1971c2'], THAM_CHIEU: ['Tham chiếu', '#d9480f'], DOI_TUONG: ['Đối tượng', '#7048e8'] }
const LOAI = { ENC: '#d9480f', TIF: '#1971c2', TIN: '#2f9e44', SHP: '#9c36b5', XYZ: '#0b7285' }
const S44 = { EXCLUSIVE: 'Exclusive', SPECIAL: 'Special', ORDER_1A: 'Order 1a', ORDER_1B: 'Order 1b', ORDER_2: 'Order 2', CHUA_DG: 'Chưa đánh giá' }
const ZOC = { A1: '#1b7f5c', A2: '#4fa37f', B: '#d6b02f', C: '#e8833a', D: '#cc4b37', U: '#8a949c' }
const info = () => {
  const v = props.value
  if (props.kind === 'trang_thai') return TRANG_THAI[v] || [v, '#64748b']
  if (props.kind === 'vai_tro') return VAI_TRO[v] || [v, '#64748b']
  if (props.kind === 'zoc') return ['CATZOC ' + v, ZOC[v] || '#8a949c']
  if (props.kind === 's44') return [S44[v] || 'Chưa đánh giá', '#475569']
  return [v, LOAI[v] || '#64748b']
}
</script>
<template><span v-if="value" class="badge" :style="{ background: info()[1] }">{{ info()[0] }}</span></template>
