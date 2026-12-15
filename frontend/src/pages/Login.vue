<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, message } from '../api'

type AuthStatus = { username: string | null; registered: boolean; registration_enabled: boolean }
const route = useRoute()
const router = useRouter()
const status = ref<AuthStatus>()
const username = ref('')
const password = ref('')
const setupPassword = ref('')
const busy = ref(false)
const error = ref('')
const registering = ref(false)
const canRegister = computed(() => status.value?.registration_enabled === true)

async function load() {
  error.value = ''
  try {
    status.value = await api<AuthStatus>('/auth/status')
    registering.value = canRegister.value && !status.value.registered
  } catch (cause) {
    error.value = message(cause)
  }
}
onMounted(load)

function switchMode() {
  registering.value = !registering.value
  error.value = ''
  password.value = ''
  setupPassword.value = ''
}

async function submit() {
  if (!status.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const credentials = { username: username.value, password: password.value }
    if (registering.value) await api('/auth/register', 'POST', { ...credentials, setup_password: setupPassword.value })
    else await api('/auth/login', 'POST', credentials)
    password.value = ''
    setupPassword.value = ''
    const next = route.query.next
    await router.replace(typeof next === 'string' && next.startsWith('/') && !next.startsWith('//')
      && !next.includes('\\') ? next : '/')
  } catch (cause) {
    error.value = message(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="auth-page">
    <section class="card auth-card" aria-labelledby="auth-title">
      <div class="brand"><img src="/stickers/lulu-snow-6.jpg" width="42" height="42" alt="">Paper Reader</div>
      <h1 id="auth-title">{{ registering ? '注册账号' : '登录' }}</h1>
      <form v-if="status" class="auth-fields" @submit.prevent="submit">
        <label>用户名<input v-model="username" required maxlength="60" autocomplete="username"></label>
        <label>密码
          <input v-model="password" type="password" required :minlength="registering ? 10 : 1"
                 maxlength="256" :autocomplete="registering ? 'new-password' : 'current-password'">
        </label>
        <label v-if="registering">注册口令
          <input v-model="setupPassword" type="password" maxlength="1024" required autocomplete="off">
        </label>
        <button class="primary" :disabled="busy" type="submit">
          {{ busy ? '处理中…' : (registering ? '注册并登录' : '登录') }}
        </button>
      </form>
      <button v-else-if="error" class="secondary" @click="load">重试</button>
      <p v-else role="status">正在加载账号状态…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button v-if="canRegister" type="button" class="link-button" :disabled="busy" @click="switchMode">
        {{ registering ? '已有账号，去登录' : '有注册口令，创建账号' }}
      </button>
      <p v-else-if="status && !status.registered" class="muted">请先在本机或服务器配置注册口令。</p>
    </section>
  </main>
</template>

<style scoped>
.auth-page { min-height: 100vh; display: grid; place-items: center; padding: 1rem; }
.auth-card { width: min(100%, 28rem); padding: 2rem; }
.brand { display: flex; align-items: center; gap: .6rem; }
.auth-fields { display: grid; gap: 1rem; }
.auth-fields label { display: grid; gap: .35rem; }
.auth-fields input { width: 100%; }
</style>
