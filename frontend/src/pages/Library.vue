<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, message, type Folder, type Paper } from '../api'
import { useReader } from '../store'
import FolderDialog, { type FolderAction } from '../components/papers/FolderDialog.vue'
import LibraryMenu from '../components/papers/LibraryMenu.vue'
import PaperCard from '../components/papers/PaperCard.vue'
import TitleBlock from '../components/TitleBlock.vue'

const store = useReader()
const router = useRouter()
const route = useRoute()
const items = ref<Paper[]>([])
const folders = ref<Folder[]>([])
const loaded = ref(false)
const error = ref('')
const query = ref('')
const filter = ref('all')
const action = ref<FolderAction>()
const selecting = ref(false)
const selected = ref(new Set<string>())

const folderMap = computed(() => new Map(folders.value.map(f => [f.id, f])))
const current = computed(() => folderMap.value.get(String(route.query.folder ?? '')))
const counts = computed(() => {
  const totals = new Map<string, number>()
  for (const { folder_id } of items.value) {
    if (folder_id) totals.set(folder_id, (totals.get(folder_id) ?? 0) + 1)
  }
  return totals
})
const summary = computed(() => {
  if (!loaded.value) return '查看原文、译文和上次阅读位置。'
  if (current.value) return `当前文件夹共 ${counts.value.get(current.value.id) || 0} 篇论文`
  return `共 ${items.value.length} 篇论文 · ${folders.value.length} 个文件夹`
})
const keyword = computed(() => query.value.trim().toLowerCase())
const filtering = computed(() => Boolean(keyword.value) || filter.value !== 'all')
const visibleFolders = computed(() => current.value || filter.value !== 'all' ? []
  : folders.value.filter(f => f.name.toLowerCase().includes(keyword.value)))
const visible = computed(() => items.value.filter(p => {
  // 首页搜索涵盖全部论文，进入文件夹后只搜索当前文件夹。
  if (current.value ? p.folder_id !== current.value.id : (!filtering.value && p.folder_id)) return false
  if (!(p.title + ' ' + p.original_filename).toLowerCase().includes(keyword.value)) return false
  return filter.value === 'all' || (filter.value === 'readable' ? p.has_document : p.translation_status === filter.value)
}))

async function load() {
  error.value = ''
  try {
    const [papers, groups] = await Promise.all([api<Paper[]>('/papers'), api<Folder[]>('/folders')])
    items.value = papers
    folders.value = groups
    loaded.value = true
  } catch (cause) { error.value = message(cause) }
}
onMounted(load)

function resetSelection() {
  selecting.value = false
  selected.value.clear()
}
function resetFilter() {
  query.value = ''
  filter.value = 'all'
}
watch(() => route.query.folder, () => {
  resetFilter()
  resetSelection()
  action.value = undefined
})
watch([loaded, () => route.query.folder, current], () => {
  if (loaded.value && route.query.folder && !current.value) {
    store.notify('文件夹不存在，已返回论文库首页')
    void router.replace('/library')
  }
})

function toggle(paper: Paper) {
  if (selected.value.has(paper.id)) selected.value.delete(paper.id)
  else selected.value.add(paper.id)
}
function toggleAll() {
  selected.value = new Set(selected.value.size === visible.value.length ? [] : visible.value.map(p => p.id))
}
function moveSelected() {
  action.value = { kind: 'move', papers: visible.value.filter(p => selected.value.has(p.id)) }
}
async function saved(notice: string) {
  const kind = action.value?.kind
  action.value = undefined
  resetSelection()
  if (kind === 'create' || kind === 'rename') resetFilter()
  if (kind === 'delete' && current.value) await router.replace('/library')
  store.notify(notice)
  await load()
}

function open(paper: Paper) { router.push(paper.has_document ? `/reader/${paper.id}` : '/tasks') }
async function retry(paper: Paper) {
  try { await api(`/papers/${paper.id}/translate`, 'POST'); await router.push('/tasks') }
  catch (cause) { error.value = message(cause) }
}
async function rename(paper: Paper) {
  const title = window.prompt('论文标题', paper.title)?.trim()
  if (!title || title === paper.title) return
  try { Object.assign(paper, await api<Paper>('/papers/' + paper.id, 'PATCH', { title })) }
  catch (cause) { error.value = message(cause) }
}

async function remove(paper: Paper) {
  if (!window.confirm(`删除「${paper.title}」及其 PDF？已收藏的单词和例句会保留。`)) return
  try {
    await api(`/papers/${paper.id}`, 'DELETE')
    items.value = items.value.filter(item => item.id !== paper.id)
    store.notify('已删除论文')
  } catch (cause) { error.value = message(cause) }
}
</script>

<template>
  <div class="library-header"><TitleBlock title="论文库" image="library" :text="summary" /></div>
  <p v-if="error" class="error" role="alert">{{ error }} <button class="link-button" @click="load">重新加载</button></p>
  <p v-if="!loaded && !error" role="status">正在加载论文库…</p>
  <div v-if="loaded" class="library">
    <div v-if="current" class="breadcrumb">
      <RouterLink to="/library">‹ 论文库首页</RouterLink>
      <h2>{{ current.name }}</h2>
      <LibraryMenu v-if="!selecting" :label="'管理文件夹 · ' + current.name">
        <button @click="action = { kind: 'rename', folder: current }">重命名</button>
        <button class="danger" @click="action = { kind: 'delete', folder: current }">删除文件夹</button>
      </LibraryMenu>
    </div>

    <div v-if="!selecting" class="card tools">
      <input v-model="query" type="search" aria-label="搜索论文" :placeholder="current ? '在当前文件夹中搜索论文' : '搜索全部论文或文件夹'">
      <select v-model="filter" aria-label="处理状态">
        <option value="all">全部状态</option><option value="readable">可阅读</option><option value="queued">待处理</option>
        <option value="running">处理中</option><option value="failed">处理失败</option>
      </select>
      <button v-if="visible.length" class="secondary" @click="selecting = true">批量移动</button>
      <button v-if="!current" class="primary" @click="action = { kind: 'create' }">＋ 新建文件夹</button>
    </div>
    <div v-else class="card tools selection">
      <button class="link-button" @click="toggleAll">{{ selected.size === visible.length ? '取消全选' : '全选' }}</button>
      <strong role="status">已选 {{ selected.size }} 篇</strong>
      <button class="secondary compact" @click="resetSelection">取消</button>
      <button class="primary compact" :disabled="!selected.size" @click="moveSelected">移动到…</button>
    </div>

    <section v-if="!selecting && visibleFolders.length" class="folder-grid" aria-label="文件夹">
      <article v-for="folder in visibleFolders" :key="folder.id" class="card folder">
        <RouterLink :to="{ path: '/library', query: { folder: folder.id } }" :title="folder.name">
          <svg width="48" height="42" viewBox="0 0 48 42" aria-hidden="true">
            <path fill="var(--color-action-bg-active)" d="M2 9a5 5 0 0 1 5-5h10q2 0 4 2l3 3h16a5 5 0 0 1 5 5v17a6 6 0 0 1-6 6H8a6 6 0 0 1-6-6Z"/>
            <rect x="6" y="12" width="35" height="18" rx="3" fill="var(--white)"/>
            <path fill="var(--yellow)" d="M2 21a5 5 0 0 1 5-5h35q5 0 4 5l-2 12a6 6 0 0 1-6 5H9a6 6 0 0 1-6-5Z"/>
          </svg>
          <span><strong>{{ folder.name }}</strong><small>{{ counts.get(folder.id) || 0 }} 篇论文</small></span>
        </RouterLink>
        <LibraryMenu :label="'管理文件夹 · ' + folder.name">
          <button @click="action = { kind: 'rename', folder }">重命名</button>
          <button class="danger" @click="action = { kind: 'delete', folder }">删除文件夹</button>
        </LibraryMenu>
      </article>
    </section>

    <div v-if="filtering && !selecting" class="section-head results">
      <span class="muted">{{ current ? '当前文件夹' : '全部位置' }} · 找到 {{ visible.length }} 篇论文</span>
      <button class="link-button" @click="resetFilter">清除筛选</button>
    </div>
    <section v-if="visible.length" class="tile-grid" aria-label="论文">
      <PaperCard v-for="paper in visible" :key="paper.id" :paper="paper" :reading-percent="paper.reading_percent"
        :folder-name="!current && paper.folder_id ? folderMap.get(paper.folder_id)?.name : undefined"
        :selecting="selecting" :selected="selected.has(paper.id)" @select="toggle" @move="action = { kind: 'move', papers: [paper] }"
        @open="open" @rename="rename" @delete="remove" @retry="retry" />
    </section>
    <div v-else-if="!filtering && current" class="card empty">
      <h2>这个文件夹还是空的</h2>
      <p class="muted">在论文库首页点击「批量移动」，就能把论文放进来。</p>
      <RouterLink class="button secondary" to="/library">返回论文库首页</RouterLink>
    </div>
    <div v-else-if="!filtering && !items.length" class="card empty">
      <h2>还没有论文</h2>
      <p class="muted">新上传的论文会先放在论文库首页。</p>
      <RouterLink class="button primary" to="/upload">上传第一篇</RouterLink>
    </div>
    <FolderDialog v-if="action" :action="action" :folders="folders" @saved="saved" @cancel="action = undefined" />
  </div>
</template>

<style scoped>
.library, .library-header { container-type: inline-size; }
.tools, .breadcrumb { display: flex; align-items: center; gap: 12px; margin-bottom: 20px; }
.tools { padding: 13px; flex-wrap: wrap; }
.tools input { flex: 1 1 200px; }
.tools select { width: auto; }
.selection { position: sticky; top: 8px; z-index: 4; border-color: var(--color-primary-border); }
.selection strong { margin-right: auto; }
.breadcrumb a { flex: none; }
.breadcrumb h2 { flex: 1; }
.results { margin-bottom: 12px; }
.folder-grid {
  display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(min(250px, 100%), 1fr));
  margin-bottom: 22px;
}
.folder { display: flex; align-items: center; gap: 4px; padding-right: 10px; border-radius: 16px; }
.folder:hover, .folder:focus-within { border-color: var(--color-pattern-line); }
.folder a {
  display: flex; align-items: center; gap: 14px; min-width: 0; flex: 1; padding: 17px 0 17px 18px;
  text-decoration: none; color: inherit; border-radius: inherit;
}
.folder svg { flex: none; }
.folder span { min-width: 0; }
.folder strong { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.folder small { display: block; margin-top: 4px; color: var(--muted); }
.empty p { margin-bottom: 18px; }
@container (max-width: 860px) {
  .tile-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (max-width: 610px) {
  .tile-grid { grid-template-columns: minmax(0, 1fr); }
  .tools { gap: 8px; padding: 10px; }
  .tools input { flex-basis: 100%; }
  .tools select, .tools button { flex: 1 1 auto; font-size: .9rem; padding-inline: 8px; }
}
@container (max-width: 345px) {
  .library-header :deep(.title-block) { min-height: 100px; padding: 12px; flex-wrap: wrap; }
  .library-header :deep(h1) { font-size: 1.55rem; }
  .library-header :deep(.title-block > div) { flex: 1 0 80px; }
  .library-header :deep(.title-block p) { font-size: .82rem; line-height: 1.45; text-wrap: balance; }
  .library-header :deep(.page-sticker) { width: 60px; }
  .library-header :deep(figcaption) { display: none; }
  .tile-grid :deep(.paper-card) { padding: 14px; }
  .tile-grid :deep(.paper-card-head) { gap: 4px; }
  .tools select { width: 100%; }
  .breadcrumb { flex-wrap: wrap; }
  .breadcrumb a { width: 100%; }
  .folder a { gap: 8px; padding-left: 10px; }
  .folder svg { width: 36px; }
}
@container (max-width: 185px) {
  .library-header :deep(.title-block) { padding: 9px; }
  .library-header :deep(.page-sticker) { width: 38px; }
  .library-header :deep(.title-block > div) { flex-basis: 68px; }
  .library-header :deep(h1) { font-size: 1.3rem; }
  .tile-grid :deep(.paper-card-head) { flex-direction: column-reverse; }
  .tile-grid :deep(.menu-wrap) { align-self: flex-end; }
  .folder svg { width: 24px; }
}
</style>
