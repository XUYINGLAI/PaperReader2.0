<script setup>
import { computed } from 'vue'
import LibraryMenu from './LibraryMenu.vue'
import StatusChip from '../common/StatusChip.vue'
import ProgressBar from '../common/ProgressBar.vue'
import {
  displayStatusOf,
  formatRelative,
  formatPercent,
} from '../../utils/format.js'

/**
 * 论文列表卡片：标题、来源、状态胶囊、阅读进度、主操作与更多菜单。
 * 主操作唯一：“继续阅读”（可阅读）或“查看进度”（处理中/失败）。
 */
import { fileUrl, statusLabels } from '../../api'

const props = defineProps({
  paper: { type: Object, required: true },
  selecting: Boolean,
  selected: Boolean,
  folderName: String,
  busy: { type: Boolean, default: false },
  /**
   * 真实阅读进度百分比（来自 /papers/{id}/progress）。
   * 注意 paper.progress 是处理进度，不能当作阅读进度。
   */
  readingPercent: { type: Number, default: null },
})

const emit = defineEmits(['open', 'delete', 'retry', 'rename', 'move', 'select'])

const status = computed(() => props.paper.has_document ? 'ready' : displayStatusOf(props.paper))
const readable = computed(() => props.paper.has_document)
const readingPercentValue = computed(() => props.readingPercent == null ? null :
  Math.round(Math.max(0, Math.min(100, props.readingPercent))))
const statusText = computed(() => props.paper.has_document && props.paper.translation_status === 'running'
  ? '可阅读 · PDF 生成中' : statusLabels[props.paper.translation_status] || '待处理')
const canRetry = computed(() => !readable.value && ['failed', 'cancelled'].includes(props.paper.translation_status))
const processing = computed(() => ['queued', 'running'].includes(props.paper.translation_status))
const readHref = computed(() => readable.value ? '/reader/' + props.paper.id : '/tasks')

</script>

<template>
  <article class="paper-card" :class="{ selecting, selected }">
    <div class="paper-card-head">
      <div class="paper-card-heading">
        <label v-if="selecting" class="paper-card-title pick">
          <input type="checkbox" :checked="selected" @change="emit('select', paper)">
          <span>{{ paper.title || '未命名论文' }}</span>
        </label>
        <RouterLink v-else class="paper-card-title clamp-2" :to="readHref" :title="paper.title || '未命名论文'">
          {{ paper.title || '未命名论文' }}
        </RouterLink>
        <div class="paper-card-chips">
          <StatusChip :status="status" :label="statusText" />
          <span class="tag">PDF</span>
          <RouterLink v-if="folderName && !selecting" class="in-folder"
            :to="{ path: '/library', query: { folder: paper.folder_id } }">{{ folderName }}</RouterLink>
        </div>
      </div>

      <LibraryMenu v-if="!selecting" :label="'更多操作 · ' + paper.title" :disabled="busy">
        <button type="button" @click="emit('move', paper)">移动到…</button>
        <button v-if="canRetry" type="button" @click="emit('retry', paper)">重试处理</button>
        <button type="button" @click="emit('rename', paper)">修改论文名称</button>
        <button type="button" class="danger" :disabled="processing" @click="emit('delete', paper)">删除论文</button>
      </LibraryMenu>
    </div>

    <p class="paper-card-meta">
      <span>导入 {{ formatRelative(paper.created_at) }}</span>
      <span aria-hidden="true">·</span>
      <span>
        阅读进度
        {{ readingPercentValue === null ? '—' : formatPercent(readingPercentValue) }}
      </span>
      <template v-if="paper.page_count">
        <span aria-hidden="true">·</span>
        <span>{{ paper.page_count }} 页</span>
      </template>
    </p>

    <ProgressBar
      v-if="readingPercentValue !== null"
      :value="readingPercentValue"
      :label="`阅读进度 ${readingPercentValue}%`"
      class="paper-card-progress"
    />

    <p v-if="status === 'failed'" class="paper-card-failed">
      处理失败，原始记录仍保留；可在更多菜单中重试，或直接查看进度。
    </p>

    <div v-if="!selecting" class="paper-card-actions">
      <button type="button" class="compact" :class="readable ? 'primary' : 'secondary'" @click="emit('open', paper)">
        {{ readable ? '继续阅读' : '查看进度' }}
      </button>
      <a :href="fileUrl(paper.id, 'original', true)">原文 PDF</a>
      <a v-if="paper.has_translation" :href="fileUrl(paper.id, 'mono', true)">译文</a>
      <a v-if="paper.has_dual" :href="fileUrl(paper.id, 'dual', true)">双语</a>
      <RouterLink v-if="paper.word_count" :to="{ path:'/words', query:{paper:paper.id} }">收藏 {{ paper.word_count }} 词</RouterLink>
      <span v-if="busy" class="paper-card-busy">
        <span class="spinner" aria-hidden="true" />
        处理中…
      </span>
    </div>
  </article>
</template>

<style scoped>
.paper-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-5);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
}

.paper-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
}

.paper-card-heading {
  min-width: 0;
  flex: 1;
}

.paper-card-title {
  display: block;
  color: var(--color-text-primary);
  font-family: var(--font-family-serif-en);
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  line-height: 1.45;
  text-decoration: none;
  word-break: break-word;
}

.paper-card-title:hover {
  color: var(--color-primary);
  text-decoration: underline;
}

.paper-card-chips {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-top: var(--space-2);
  flex-wrap: wrap;
}

.paper-card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-xs);
}

.paper-card-progress {
  max-width: 360px;
}

.paper-card-failed {
  font-size: var(--font-size-xs);
  color: var(--color-danger);
}

.paper-card-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.paper-card-busy {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1-5);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-xs);
}
.paper-card.selecting { position: relative; }
.paper-card.selected { background: var(--soft); border-color: var(--color-primary); }
.paper-card-title.pick { display: flex; gap: 12px; cursor: pointer; }
.pick input { position: relative; z-index: 1; flex: none; margin-top: 3px; cursor: pointer; }
.pick::after { content: ""; position: absolute; inset: 0; }
.pick:hover { text-decoration: none; }
.in-folder {
  max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  padding: 3px 8px; font-size: var(--font-size-xs); border-radius: var(--radius-sm); background: var(--soft);
}
</style>
