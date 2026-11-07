<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuth } from '../stores/auth'
import { errText } from '../api'

const auth = useAuth(), router = useRouter()
const u = ref(''), p = ref(''), err = ref(''), busy = ref(false)
async function go() {
  err.value = ''; busy.value = true
  try { await auth.login(u.value, p.value); await auth.loadLookups(); router.push('/') }
  catch (e) { err.value = errText(e) } finally { busy.value = false }
}
</script>
<template>
  <div class="wrap">
    <form class="card box" @submit.prevent="go">
      <h1>≋ CSDL đo đạc biển</h1><p class="muted">Đăng nhập để tiếp tục</p>
      <label class="field">Tên đăng nhập<input v-model="u" autocomplete="username" required autofocus /></label>
      <label class="field">Mật khẩu<input v-model="p" type="password" autocomplete="current-password" required /></label>
      <div v-if="err" class="callout err">{{ err }}</div>
      <button class="primary" :disabled="busy">{{ busy ? 'Đang đăng nhập…' : 'Đăng nhập' }}</button>
    </form>
  </div>
</template>
<style scoped>.wrap{height:100%;display:grid;place-items:center;padding:16px}.box{width:340px;display:grid;gap:12px}</style>
