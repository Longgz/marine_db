<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, RouterLink, RouterView } from 'vue-router'
import { useAuth } from './stores/auth'

const route = useRoute(), auth = useAuth()
onMounted(() => auth.user && auth.loadLookups())
const menu = computed(() => [
  { to: '/', label: 'Tổng quan', icon: '▦' }, { to: '/ban-do', label: 'Bản đồ', icon: '◎' },
  { to: '/nguon', label: 'Nguồn dữ liệu', icon: '☰' }, { to: '/dot-khao-sat', label: 'Đợt khảo sát', icon: '⚓' },
  ...(auth.isEditor ? [{ to: '/nhap', label: 'Nhập dữ liệu', icon: '⇪' }] : []),
])
const active = (to) => (to === '/' ? route.path === '/' : route.path.startsWith(to) || route.meta.parent === to)
const ROLE = { VIEWER: 'Người xem', EDITOR: 'Chuyên viên nhập', REVIEWER: 'Kiểm soát chất lượng', ADMIN: 'Quản trị' }
</script>

<template>
  <RouterView v-if="route.meta.public || !auth.user" />
  <div v-else class="shell">
    <aside class="side">
      <div class="brand"><span class="logo">≋</span><div><b>MARINE</b><div class="small muted">CSDL đo đạc biển</div></div></div>
      <nav>
        <RouterLink v-for="m in menu" :key="m.to" :to="m.to" :class="{ on: active(m.to) }"><span class="ic" aria-hidden="true">{{ m.icon }}</span>{{ m.label }}</RouterLink>
      </nav>
      <div class="me">
        <div><b>{{ auth.user.ho_ten }}</b></div><div class="small muted">{{ ROLE[auth.role] }}</div>
        <button class="ghost small" @click="auth.logout()">Đăng xuất</button>
      </div>
    </aside>
    <main :class="{ full: route.meta.full }"><RouterView /></main>
  </div>
</template>

<style scoped>
.shell { display:grid; grid-template-columns:230px 1fr; height:100% }
.side { background:var(--surface); border-right:1px solid var(--border); display:flex; flex-direction:column; padding:14px 10px }
.brand { display:flex; gap:10px; align-items:center; padding:4px 8px 16px } .logo { font-size:26px; color:var(--brand); line-height:1 }
nav { display:flex; flex-direction:column; gap:2px; flex:1 }
nav a { display:flex; gap:10px; align-items:center; padding:9px 10px; border-radius:6px; color:var(--text); text-decoration:none }
nav a:hover { background:var(--bg) } nav a.on { background:var(--brand-soft); color:var(--brand); font-weight:600 } .ic { width:18px; text-align:center }
.me { border-top:1px solid var(--border); padding:10px 6px 0 }
main { overflow:auto; padding:22px 26px } main.full { padding:0; overflow:hidden }
@media (max-width: 900px) { .shell { grid-template-columns:1fr; grid-template-rows:auto 1fr } .side { flex-direction:row; align-items:center; overflow:auto; padding:6px }
  nav { flex-direction:row } .me, .brand .small { display:none } main { padding:14px } }
</style>
