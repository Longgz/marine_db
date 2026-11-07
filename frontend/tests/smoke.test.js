// Kiểm thử giao diện bằng PHẢN HỒI THẬT của backend (tests/fixtures.json do tools/smoke_test.py --dump tạo ra).
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import fx from './fixtures.json'

vi.mock('../src/api', async (orig) => ({ ...(await orig()), http: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }, download: vi.fn() }))
vi.mock('maplibre-gl', () => {
  class FakeMap {
    constructor(options) { this.h = {}; this.src = {}; this.layers = new Set(); this.style = {}; this.options = options; this.controls = []; this.layerOrder = []; globalThis.__map = this; this.doubleClickZoom = { enable() {}, disable() {} } }
    on(ev, cb) { this.h[ev] = cb } addControl(control) { this.controls.push(control) } remove() {} fitBounds() {} setPaintProperty() {} setFilter() {}
    addSource(id, source) { this.src[id] = { ...source, setData(d) { this.data = d } } } getSource(id) { return this.src[id] }
    removeSource(id) { delete this.src[id] }
    addLayer(l, before) { this.layers.add(l.id); this.layerOrder.splice(before ? this.layerOrder.indexOf(before) : this.layerOrder.length, 0, l.id) }
    removeLayer(id) { this.layers.delete(id); this.layerOrder = this.layerOrder.filter((x) => x !== id) }
    getLayer(id) { return this.layers.has(id) } getCanvas() { return { style: {} } } queryRenderedFeatures() { return [] }
  }
  return { default: { Map: FakeMap, NavigationControl: class {}, ScaleControl: class {}, AttributionControl: class { constructor(options) { this.options = options } } } }
})
import { http } from '../src/api'
import { useAuth } from '../src/stores/auth'
import Dashboard from '../src/views/Dashboard.vue'
import Sources from '../src/views/Sources.vue'
import SourceDetail from '../src/views/SourceDetail.vue'
import Surveys from '../src/views/Surveys.vue'
import Import from '../src/views/Import.vue'
import MapView from '../src/views/MapView.vue'
import Badge from '../src/components/Badge.vue'

const GET = (url) => {
  if (url === '/danh-muc/') return fx.danh_muc
  if (url === '/tong-quan/') return fx.tong_quan
  if (url === '/nguon/') return fx.nguon_list
  if (url.startsWith('/nguon/')) return fx.nguon_detail
  if (url === '/dot-khao-sat/') return fx.dot
  if (url === '/du-an/') return fx.du_an
  if (url === '/khu-vuc/') return fx.khu_vuc
  if (url === '/lan-nhap/') return fx.lan_nhap_list
  if (url.startsWith('/lan-nhap/')) return fx.lan_nhap_checked
  if (url === '/ban-do/footprints/') return fx.footprints
  if (url === '/tra-cuu/khoang-trong/') return fx.gaps
  throw new Error('chưa giả lập GET ' + url)
}
beforeEach(() => {
  vi.clearAllMocks(); vi.useRealTimers()
  http.get.mockImplementation(async (u) => ({ data: GET(u) }))
  http.post.mockImplementation(async (u) => ({ data: u === '/tra-cuu/vung/' ? fx.query_ok : u.endsWith('luu_nhap/') ? fx.lan_nhap_committed : { id: 7, trang_thai: 'QUEUED' } }))
})
async function mountView(C, { role = 'ADMIN', path = '/', props } = {}) {
  const pinia = createPinia(); setActivePinia(pinia)
  const auth = useAuth(); auth.user = { username: 't', ho_ten: 'Tester', role }
  const stub = { template: '<div/>' }
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/nguon/:id', component: stub }, { path: '/:p(.*)*', component: stub }] })
  router.push(path); await router.isReady()
  const w = mount(C, { props, global: { plugins: [pinia, router] }, attachTo: document.body })
  await flushPromises(); return w
}

describe('giao diện với dữ liệu thật', () => {
  it('Badge hiển thị nhãn tiếng Việt', () => {
    expect(mount(Badge, { props: { kind: 'trang_thai', value: 'DA_DUYET' } }).text()).toBe('Đã duyệt')
    expect(mount(Badge, { props: { kind: 'vai_tro', value: 'THAM_CHIEU' } }).text()).toBe('Tham chiếu')
    expect(mount(Badge, { props: { kind: 's44', value: 'ORDER_1A' } }).text()).toBe('Order 1a')
    expect(mount(Badge, { props: { kind: 'zoc', value: 'A1' } }).text()).toBe('CATZOC A1')
  })
  it('Tổng quan: KPI và biểu đồ theo năm', async () => {
    const w = await mountView(Dashboard)
    expect(w.text()).toContain('Nguồn đã duyệt'); expect(w.find('.kpi b').text()).toBe('8')
    expect(w.text()).toContain('2025'); expect(w.text()).toContain('1997'); expect(w.text()).toContain('km² đã đo')
    expect(w.text()).toContain('không chứng minh vùng đã khảo sát')
  })
  it('Nguồn dữ liệu: bảng 8 nguồn, có nhãn vai trò / trạng thái', async () => {
    const w = await mountView(Sources)
    expect(w.findAll('tbody tr')).toHaveLength(8); expect(w.text()).toContain('8 nguồn')
    expect(w.text()).toContain('Đo trực tiếp'); expect(w.text()).toContain('Đối tượng'); expect(w.text()).toContain('Đã duyệt')
    expect(w.text()).toContain('Xuất GeoJSON')
  })
  it('Chi tiết nguồn: thông tin, tệp, nhật ký (KSCL/quản trị)', async () => {
    const w = await mountView(SourceDetail, { path: `/nguon/${fx.nguon_detail.id}` })
    expect(w.find('h1').text()).toBe(fx.nguon_detail.ten); expect(w.text()).toContain('Đợt khảo sát'); expect(w.text()).toContain('Mốc độ sâu')
    const tabs = w.findAll('.tabs button').map((b) => b.text()); expect(tabs).toEqual(['Thông tin', 'Tệp', 'Nguồn gốc', 'Phiên bản', 'Nhật ký'])
    await w.findAll('.tabs button')[1].trigger('click')
    expect(w.text()).toContain('Tải về'); expect(w.text()).toContain(fx.nguon_detail.phien_ban[0].tep[0].duong_dan)
    await w.findAll('.tabs button')[4].trigger('click'); expect(w.text()).toContain('Duyệt')
  })
  it('Đợt khảo sát: 3 đợt, quản trị có nút Thêm; chuyên viên không sửa dự án', async () => {
    const w = await mountView(Surveys)
    expect(w.findAll('tbody tr')).toHaveLength(3); expect(w.text()).toContain('S2025-03'); expect(w.text()).toContain('+ Thêm')
    const e = await mountView(Surveys, { role: 'EDITOR' }); await e.findAll('.tabs button')[1].trigger('click')
    expect(e.text()).toContain('chỉ quản trị mới sửa'); expect(e.text()).not.toContain('+ Thêm')
  })
  it('Nhập dữ liệu: chọn gói → kiểm tra → lưu nháp', async () => {
    vi.useFakeTimers()
    const w = await mountView(Import)
    expect(w.text()).toContain('Kéo thả gói ZIP'); expect(w.text()).toContain('Tải mẫu Excel chuẩn')
    const input = w.find('input[type=file]'); Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'goi.zip')] })
    await input.trigger('change'); expect(w.text()).toContain('goi.zip')
    await w.find('button.primary').trigger('click'); await flushPromises()
    await vi.advanceTimersByTimeAsync(1600); await flushPromises()
    expect(w.text()).toContain('Gói hợp lệ, sẵn sàng lưu nháp'); expect(w.findAll('tbody tr').length).toBeGreaterThanOrEqual(8)
    const commit = w.findAll('button').find((b) => b.text() === 'Lưu hồ sơ nháp'); expect(commit.attributes('disabled')).toBeUndefined()
    await commit.trigger('click'); await flushPromises()
    expect(w.text()).toContain('Đã lưu 8 nguồn ở trạng thái NHÁP'); expect(w.text()).toContain('Người nhập không tự duyệt')
  })
  it('Nhập dữ liệu: gói còn lỗi chặn thì khóa nút lưu', async () => {
    vi.useFakeTimers()
    const bad = structuredClone(fx.lan_nhap_checked); bad.ket_qua.tong = { nguon: 8, loi: 2, canh_bao: 0, co_loi_chan: true }
    bad.ket_qua.nguon[0].loi = [{ muc: 'LOI', ma_kt: 'X', noi_dung: 'Đường dẫn phải tương đối' }]
    http.get.mockImplementation(async (u) => ({ data: u.startsWith('/lan-nhap/') && u !== '/lan-nhap/' ? bad : GET(u) }))
    const w = await mountView(Import); const input = w.find('input[type=file]')
    Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'goi.zip')] }); await input.trigger('change')
    await w.find('button.primary').trigger('click'); await flushPromises(); await vi.advanceTimersByTimeAsync(1600); await flushPromises()
    expect(w.text()).toContain('Còn lỗi chặn'); expect(w.text()).toContain('Đường dẫn phải tương đối')
    expect(w.findAll('button').find((b) => b.text() === 'Lưu hồ sơ nháp').attributes('disabled')).toBeDefined()
  })
  it('Bản đồ: vẽ vùng bằng click + đúp → drawer trả lời 3 câu hỏi', async () => {
    const w = await mountView(MapView)
    const m = globalThis.__map; await m.h.load(); await flushPromises()
    expect(m.src.fp.data.features).toHaveLength(8)
    await w.find('.tools button.primary').trigger('click')
    for (const p of [[107.006, 10.003], [107.014, 10.003], [107.014, 10.012], [107.014, 10.012]]) m.h.click({ lngLat: { lng: p[0], lat: p[1] }, point: {} })
    m.h.click({ lngLat: { lng: 107.006, lat: 10.012 }, point: {} }); m.h.click({ lngLat: { lng: 107.006, lat: 10.012 }, point: {} })
    await flushPromises(); expect(w.text()).toContain('km²')
    m.h.dblclick(); await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/tra-cuu/vung/', expect.objectContaining({ geometry: expect.objectContaining({ type: 'Polygon' }) }))
    const t = w.find('.drawer').text()
    expect(t).toContain('1. Đã đo chưa'); expect(t).toContain('2. Dữ liệu gốc ở đâu'); expect(t).toContain('3. Có cần khảo sát lại không'); expect(t).toContain('Không cần')
    expect(t).toContain('Tệp:'); expect(t).toContain('Gán ranh')
    expect(m.src.draw.data.features.length).toBeGreaterThan(0)
    const sources = ['fp', 'draw', 'overlay'].map((id) => m.src[id])
    const select = w.find('select[aria-label="Nền bản đồ"]')
    await select.setValue('osm')
    expect(m.src.base.tiles).toEqual(['https://tile.openstreetmap.org/{z}/{x}/{y}.png'])
    expect(m.src.base.maxzoom).toBe(19)
    expect(m.src.base.attribution).toContain('https://www.openstreetmap.org/copyright')
    expect(m.controls.some((c) => c.options?.compact === false)).toBe(true)
    expect(m.layerOrder.indexOf('base')).toBeLessThan(m.layerOrder.indexOf('fp-fill'))
    await select.setValue('none')
    expect(m.src.base).toBeUndefined(); expect(m.getLayer('base')).toBe(false)
    sources.forEach((source, i) => expect(m.src[['fp', 'draw', 'overlay'][i]]).toBe(source))
    expect(w.find('.drawer').text()).toBe(t)
    await select.setValue('osm')
    expect(m.layerOrder.filter((id) => id === 'base')).toHaveLength(1)
    w.unmount()
  })
  it('Bản đồ: nền phẳng không tải OSM; lỗi tile vẫn cho phép tắt nền', async () => {
    vi.stubEnv('VITE_BASEMAP_TILES', '')
    const w = await mountView(MapView), m = globalThis.__map
    await m.h.load(); await flushPromises()
    expect(m.options.style.sources).toEqual({})
    expect(m.src.base).toBeUndefined()
    const select = w.find('select[aria-label="Nền bản đồ"]')
    await select.setValue('osm')
    m.h.error({ sourceId: 'base' }); await flushPromises()
    expect(w.find('[role="status"]').text()).toContain('Không tải được nền bản đồ')
    await select.setValue('none')
    expect(w.find('[role="status"]').exists()).toBe(false)
    expect(m.src.fp.data.features).toHaveLength(8)
    w.unmount(); vi.unstubAllEnvs()
  })
  it('Bản đồ: giữ nền đã cấu hình và chuyển qua OSM rồi trở lại', async () => {
    vi.stubEnv('VITE_BASEMAP_TILES', 'https://maps.example.test/{z}/{x}/{y}.png')
    const w = await mountView(MapView), m = globalThis.__map
    await m.h.load(); await flushPromises()
    expect(m.src.base.tiles).toEqual(['https://maps.example.test/{z}/{x}/{y}.png'])
    const select = w.find('select[aria-label="Nền bản đồ"]')
    await select.setValue('osm'); await select.setValue('custom')
    expect(m.src.base.tiles).toEqual(['https://maps.example.test/{z}/{x}/{y}.png'])
    expect(m.src.fp.data.features).toHaveLength(8)
    w.unmount(); vi.unstubAllEnvs()
  })
  it('Bản đồ: bấm Khoảng trống / cũ nạp lớp phủ', async () => {
    const w = await mountView(MapView); const m = globalThis.__map; await m.h.load(); await flushPromises()
    await w.findAll('.tools button').find((b) => b.text().includes('Khoảng trống')).trigger('click'); await flushPromises()
    expect(w.find('.drawer').text()).toContain('Khu vực quan tâm'); expect(m.src.overlay.data.features.length).toBeGreaterThan(0)
  })
})
