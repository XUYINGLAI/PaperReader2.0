<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, message, type Task } from '../api'
import TitleBlock from '../components/TitleBlock.vue'

type Row = Task & { title: string; paper_id: string; batch_id: string | null; request_id: string | null; created_at: string }
type TaskList = { items: Row[]; batch_ids: string[]; batch_aliases: Record<string, string>; paused_code: number | null }
const labels = { queued:'等待中', running:'处理中', completed:'已完成', failed:'失败', cancelled:'已取消' }
const statusOrder = ['queued', 'running', 'completed', 'failed', 'cancelled'] as const
const rows = ref<Row[]>([])
const batches = ref<string[]>([])
const now = ref(Date.now())
const paused = ref<number|null>(null)
const error = ref('')
const route = useRoute()
const filter = ref(typeof route.query.batch === 'string' ? route.query.batch : '')
const papers = computed(() => {
  const groups = new Map<string, { current: Row; previous: Row[] }>()
  for (const row of rows.value) {
    if (filter.value && row.batch_id !== filter.value) continue
    const group = groups.get(row.paper_id)
    if (group) group.previous.push(row)
    else groups.set(row.paper_id, { current: row, previous: [] })
  }
  return [...groups.values()]
})
const counts = computed(() => {
  const result = { queued: 0, running: 0, completed: 0, failed: 0, cancelled: 0 }
  for (const { current } of papers.value) result[current.status]++
  return result
})
const progress = computed(() => papers.value.length
  ? Math.round(papers.value.reduce((sum, { current }) => sum + current.progress, 0) / papers.value.length)
  : 0)
const timeFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'medium' })
let timer: ReturnType<typeof setInterval> | undefined
let loading = false

function stageTime(task: Row) {
  const stage = task.stage_history?.at(-1)
  if (!stage) return ''
  const seconds = Math.max(0, Math.floor((now.value - Date.parse(stage.started_at)) / 1000))
  return seconds < 60 ? `${seconds} 秒` : `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

async function load() {
  now.value = Date.now()
  if (loading) return
  loading = true
  try {
    const result = await api<TaskList>('/tasks')
    rows.value = result.items
    batches.value = result.batch_ids
    filter.value = result.batch_aliases[filter.value] || filter.value
    paused.value = result.paused_code
  } catch (cause) { error.value = message(cause) }
  finally { loading = false }
}
onMounted(() => { load(); timer = setInterval(load, 1500) })
onBeforeUnmount(() => clearInterval(timer))

async function act(row: Row) {
  error.value = ''
  try {
    if (['queued','running'].includes(row.status)) await api(`/tasks/${row.id}/cancel`, 'POST')
    else await api(`/papers/${row.paper_id}/translate`, 'POST')
    await load()
  } catch (cause) { error.value = message(cause) }
}
</script>

<template>
  <TitleBlock title="翻译任务" text="每篇论文独立处理，关闭页面后队列继续运行。" image="tasks" />
  <p v-if="paused" class="error" role="alert">
    {{ paused === 402 ? 'DeepSeek 账户余额不足' : 'DeepSeek 账户认证失败' }}。等待任务已暂停，排除问题后重试失败任务。
  </p>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <div class="card panel">
    <div class="section-head">
      <label>上传批次 <select v-model="filter"><option value="">全部批次</option>
        <option v-for="(id,index) in batches" :key="id" :value="id">批次 {{ index + 1 }}</option></select></label>
      <RouterLink class="button primary" to="/upload">继续上传</RouterLink>
    </div>
    <p v-if="!papers.length" class="muted">当前没有翻译任务。</p>
    <template v-else>
      <p>共 {{ papers.length }} 篇 · 处理进度 {{ progress }}%</p>
      <ul class="batch-counts">
        <li v-for="status in statusOrder" :key="status">{{ labels[status] }} {{ counts[status] }}</li>
      </ul>
      <progress :value="progress" max="100" aria-label="批次处理进度" />
      <article v-for="{ current: row, previous } in papers" :key="row.paper_id" class="task-row">
        <div>
          <strong>{{ row.title }}</strong>
          <p v-if="row.status === 'running'">
            处理中 · {{ row.current_stage }} · {{ Math.round(row.progress) }}%
            <template v-if="row.reading_ready"> · 已可阅读</template>
            <template v-if="stageTime(row)"> · 本阶段已用 {{ stageTime(row) }}</template>
          </p>
          <p v-else-if="row.status === 'failed'">
            失败 · 最后阶段 {{ row.stage_history?.at(-1)?.name || '未记录' }} · {{ Math.round(row.progress) }}%
          </p>
          <p v-else-if="row.reading_ready && row.pdf_ready && row.status === 'completed'">已完成 · PDF 已就绪</p>
          <p v-else>{{ labels[row.status] }} · {{ row.current_stage }} · {{ Math.round(row.progress) }}%</p>
          <progress v-if="row.status === 'running'" :value="row.progress" max="100" aria-label="论文处理进度" />
          <p v-if="row.error_message" class="error">{{ row.error_message }}<span v-if="row.request_id"> · 请求编号 {{ row.request_id }}</span></p>
          <p v-if="row.status === 'failed' && row.peak_memory_mib != null" class="muted">
            采样到的进程树内存峰值 {{ (row.peak_memory_mib / 1024).toFixed(2) }} GiB
          </p>
          <details v-if="row.stage_history?.length || previous.length">
            <summary>处理详情<template v-if="previous.length"> · {{ previous.length }} 次历史记录</template></summary>
            <ol v-if="row.stage_history?.length">
              <li v-for="stage in row.stage_history" :key="stage.started_at">
                {{ timeFormat.format(new Date(stage.started_at)) }} · {{ stage.name }}
              </li>
            </ol>
            <details v-for="attempt in previous" :key="attempt.id">
              <summary>{{ timeFormat.format(new Date(attempt.created_at)) }} · {{ labels[attempt.status] }} · {{ Math.round(attempt.progress) }}%</summary>
              <p>最后阶段 {{ attempt.stage_history?.at(-1)?.name || '未记录' }}</p>
              <p v-if="attempt.error_message" class="error">{{ attempt.error_message }}<span v-if="attempt.request_id"> · 请求编号 {{ attempt.request_id }}</span></p>
              <ol v-if="attempt.stage_history?.length">
                <li v-for="stage in attempt.stage_history" :key="stage.started_at">
                  {{ timeFormat.format(new Date(stage.started_at)) }} · {{ stage.name }}
                </li>
              </ol>
            </details>
          </details>
        </div>
        <RouterLink v-if="row.reading_ready ?? (row.status === 'completed')" :to="'/reader/' + row.paper_id">打开阅读器</RouterLink>
        <button v-else class="compact secondary" @click="act(row)">{{ ['queued','running'].includes(row.status) ? '取消' : '重试' }}</button>
      </article>
    </template>
  </div>
</template>

<style scoped>
.task-row{display:flex;justify-content:space-between;align-items:center;gap:1rem;padding:1rem 0;border-top:1px solid var(--line,#eeddb9)}
.task-row>div{min-width:0;flex:1}.task-row progress{max-width:23rem}
.batch-counts{display:flex;flex-wrap:wrap;gap:.25rem 1rem;padding:0;list-style:none}
.task-row details{margin-top:.5rem}
.task-row summary{cursor:pointer}
</style>

