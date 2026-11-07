import axios from 'axios'

export const http = axios.create({ baseURL: '/api' })

http.interceptors.request.use((cfg) => {
  const t = localStorage.getItem('token')
  if (t) cfg.headers.Authorization = `Token ${t}`
  return cfg
})
http.interceptors.response.use((r) => r, (e) => {
  if (e.response?.status === 401 && !location.pathname.startsWith('/dang-nhap')) {
    localStorage.removeItem('token'); location.href = '/dang-nhap'
  }
  return Promise.reject(e)
})

/** Chuỗi lỗi dễ đọc từ phản hồi DRF. */
export function errText(e) {
  const d = e.response?.data
  if (!d) return e.message || 'Lỗi kết nối'
  if (typeof d === 'string') return d.slice(0, 300)
  if (Array.isArray(d)) return d.join(' ')
  if (d.detail) return String(d.detail)
  return Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(' ') : v}`).join(' | ')
}

/** Tải tệp có kèm token rồi lưu xuống máy. */
export async function download(url, fallbackName) {
  const r = await http.get(url, { responseType: 'blob' })
  const cd = r.headers['content-disposition'] || ''
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)
  const a = document.createElement('a')
  a.href = URL.createObjectURL(r.data); a.download = m ? decodeURIComponent(m[1]) : fallbackName
  a.click(); URL.revokeObjectURL(a.href)
}

export const fmtDate = (s) => (s ? s.split('-').reverse().join('/') : '—')
export const fmtNum = (n, d = 1) => (n == null ? '—' : Number(n).toLocaleString('vi-VN', { maximumFractionDigits: d }))
export const fmtSize = (b) => (b > 1e9 ? (b / 1e9).toFixed(2) + ' GB' : b > 1e6 ? (b / 1e6).toFixed(1) + ' MB' : (b / 1e3).toFixed(1) + ' KB')
