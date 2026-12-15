<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useReader } from './store'
import { api, message } from './api'
const reader = useReader()
const route = useRoute()
const loggingOut = ref(false)
async function signOut() {
  loggingOut.value = true
  try {
    await api('/auth/logout', 'POST')
    window.location.replace('/login')
  } catch (cause) {
    reader.notify(message(cause))
    loggingOut.value = false
  }
}
const preference = ref(localStorage.getItem('paper-nav-collapsed') === 'true')
const inReader = computed(() => route.path.startsWith('/reader/'))
const collapsed = ref(preference.value)
watch(inReader, active => { collapsed.value = active || preference.value }, { immediate:true })
function toggle() {
  collapsed.value = !collapsed.value
  if (!inReader.value) {
    preference.value = collapsed.value
    localStorage.setItem('paper-nav-collapsed', String(preference.value))
  }
}
function focusMain() { document.getElementById('main')?.focus() }
const links = [
  { to: '/', name: '首页', icon: '⌂' },
  { to: '/library', name: '论文库', icon: '▤' },
  { to: '/tasks', name: '翻译任务', icon: '≡' },
  { to: '/words', name: '单词本', icon: 'Aa' },
  { to: '/review', name: '每日复习', icon: '↻' },
  { to: '/settings', name: '设置', icon: '⚙' },
]
</script>

<template>
  <RouterView v-if="route.path === '/login'" />
  <template v-else>
  <button class="skip-main link-button" @click="focusMain">跳到主内容</button>
  <div class="app-frame" :class="{ 'is-collapsed':collapsed }">
    <aside class="app-nav">
      <RouterLink class="brand" to="/"><img src="/stickers/lulu-snow-5.jpg" alt="" width="38" height="38"><span>Paper Reader</span></RouterLink>
      <button class="nav-toggle secondary compact" :aria-expanded="!collapsed" @click="toggle">{{ collapsed ? '☰' : '☰ 收起导航' }}</button>
      <RouterLink class="button primary compact" to="/upload" aria-label="上传论文" title="上传论文">{{ collapsed ? '＋' : '＋ 上传论文' }}</RouterLink>
      <nav aria-label="主导航">
        <RouterLink v-for="link in links" :key="link.to" :to="link.to" :aria-label="link.name" :title="link.name" exact-active-class="active">
          <b aria-hidden="true">{{ link.icon }}</b><span>{{ link.name }}</span>
        </RouterLink>
      </nav>
      <button class="secondary compact" :disabled="loggingOut" aria-label="退出登录" @click="signOut">{{ collapsed ? '↪' : '退出登录' }}</button>
    </aside>
    <main id="main" tabindex="-1" :class="inReader ? 'reader-frame' : 'shell page-frame'"><RouterView :key="$route.path" /></main>
  </div>
  <div v-if="reader.notice" class="toast" role="status">{{ reader.notice }}</div>
  </template>
</template>

