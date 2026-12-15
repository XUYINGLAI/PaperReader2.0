<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PageSticker from '../components/PageSticker.vue'
import ProgressBar from '../components/common/ProgressBar.vue'
import { api, message, type Paper, type Stats } from '../api'
import { formatRelative } from '../utils/format.js'

type Dashboard = Stats & { papers: number; recent: Paper[] }
const dashboard = ref<Dashboard>()
const error = ref('')
async function load() {
  error.value = ''
  try {
    const home = await api<Dashboard>('/dashboard')
    dashboard.value = home
    const results = await Promise.allSettled(home.recent.map(paper => api<Paper>(`/papers/${paper.id}`)))
    dashboard.value = { ...home, recent: home.recent.map((paper, index) => {
      const result = results[index]
      return result.status === 'fulfilled' ? result.value : paper
    }) }
  }
  catch (cause) { error.value = message(cause) }
}
onMounted(load)
</script>

<template>
  <div class="dashboard">
    <header class="dashboard-header card panel">
      <div class="dashboard-header-main">
        <h1>Paper Reader 2.0</h1>
        <p>双语阅读工作台</p>
        <RouterLink class="button primary" to="/upload">＋ 新建阅读</RouterLink>
      </div>
      <PageSticker name="home" />
    </header>
    <div v-if="error" class="error" role="alert">
      {{ error }} <button type="button" class="link-button" @click="load">重试</button>
    </div>
    <div v-else class="stat-grid" aria-label="阅读和学习统计">
      <RouterLink class="card stat" to="/library"><span>论文总数</span><strong>{{ dashboard?.papers ?? '—' }}</strong><small>查看我的论文 →</small></RouterLink>
      <RouterLink class="card stat" to="/review"><span>待复习词数</span><strong>{{ dashboard?.due ?? '—' }}</strong><small>开始复习 →</small></RouterLink>
      <RouterLink class="card stat" to="/words"><span>已收藏词数</span><strong>{{ dashboard?.total ?? '—' }}</strong><small>打开单词本 →</small></RouterLink>
    </div>
    <section v-if="dashboard" class="recent-section" aria-label="最近阅读">
      <div class="section-head"><h2>最近阅读</h2><RouterLink to="/library">查看全部 →</RouterLink></div>
      <ul v-if="dashboard.recent.length" class="recent-list">
        <li v-for="paper in dashboard.recent" :key="paper.id" class="card">
          <RouterLink class="recent-item" :to="(paper.has_document ?? paper.translation_status === 'completed') ? '/reader/' + paper.id : '/tasks'">
            <div class="recent-main">
              <strong>{{ paper.title }}</strong>
              <small>PDF · {{ formatRelative(paper.last_read_at || paper.created_at) }} · 第 {{ paper.reading_page }} / {{ paper.page_count }} 页</small>
              <ProgressBar v-if="paper.reading_percent != null" :value="paper.reading_percent" label="阅读进度" />
            </div>
            <span>{{ (paper.has_document ?? paper.translation_status === 'completed') ? '继续阅读' : '查看进度' }} →</span>
          </RouterLink>
        </li>
      </ul>
      <div v-else class="card panel">
        <h2>从第一篇论文开始</h2>
        <p class="muted">上传 PDF 后会自动排队。打开论文后，可以在这里继续阅读。</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.dashboard { display: flex; flex-direction: column; gap: 22px; }
.dashboard-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: clamp(16px, 4vw, 34px); margin: 0; background: linear-gradient(110deg, #fff8e3, #ffe49b); }
.dashboard-header-main { display: grid; justify-items: start; gap: 10px; min-width: 0; }
.dashboard-header h1 { font-family: var(--font-family-serif-en); font-size: clamp(1.8rem, 4vw, 3.15rem); }
.dashboard-header p { color: var(--muted); }
.stat-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.stat-grid small, .recent-item small { color: var(--muted); }
.recent-list { display: grid; gap: 9px; padding: 0; list-style: none; }
.recent-item { padding: 13px 17px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.recent-main { min-width: 0; display: grid; gap: 4px; }
.recent-item > span { flex: none; }
.recent-item strong { overflow-wrap: anywhere; }
.recent-section > .panel { margin-top: 10px; }
@media (max-width: 600px) {
  .dashboard-header :deep(.page-sticker) { width: 75px; }
  .stat-grid { grid-template-columns: 1fr; }
  .recent-item { align-items: flex-start; }
}
</style>
