import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { api } from './api'
import './styles/tokens.css'
import './styles/reader.css'
import './style.css'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to) {
    // 只处理设置页的日志锚点，其他页面仍从顶部开始。
    if (to.path === '/settings' && to.hash) {
      const entry = document.getElementById(to.hash.slice(1))
      if (entry?.matches('#changelog, #changelog article')) {
        entry.focus({ preventScroll: true })
        return { el: entry, top: 20 }
      }
    }
    return { top: 0 }
  },
  routes: [
    { path: '/login', component: () => import('./pages/Login.vue') },
    { path: '/', component: () => import('./pages/Home.vue') },
    { path: '/upload', component: () => import('./pages/Upload.vue') },
    { path: '/tasks', component: () => import('./pages/Tasks.vue') },
    { path: '/library', alias: '/papers', component: () => import('./pages/Library.vue') },
    { path: '/reader/:id', alias: '/papers/:id/read', component: () => import('./pages/Reader.vue') },
    { path: '/words', alias: '/vocabulary', component: () => import('./pages/Words.vue') },
    { path: '/words/:id', component: () => import('./pages/WordDetail.vue') },
    { path: '/review', component: () => import('./pages/Review.vue') },
    { path: '/settings', component: () => import('./pages/Settings.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
// Preserve Project1 bookmarks that used hash routing.
const legacyPath = location.pathname === '/' && location.hash.startsWith('#/') ? location.hash.slice(1) : ''
if (/^\/(?:papers(?:\/[^/]+\/read)?|vocabulary|review|settings|upload)(?:\?|$)/.test(legacyPath)) {
  history.replaceState(history.state, '', legacyPath)
}
router.beforeEach(async to => {
  if (to.path === '/login') return true
  try {
    const user = await api<{ username: string | null }>('/auth/status')
    if (user.username) return true
  } catch {
    // The login screen can display connection errors and retry.
  }
  return { path: '/login', query: { next: to.fullPath } }
})

window.addEventListener('paper-reader-session-ended', () => {
  if (router.currentRoute.value.path !== '/login') {
    void router.replace({ path: '/login', query: { next: router.currentRoute.value.fullPath } })
  }
})
createApp(App).use(createPinia()).use(router).mount('#app')

