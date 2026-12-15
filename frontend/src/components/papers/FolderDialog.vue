<script lang="ts">
import type { Folder, Paper } from '../../api'

export type FolderAction =
  | { kind: 'create' }
  | { kind: 'rename' | 'delete'; folder: Folder }
  | { kind: 'move'; papers: Paper[] }
</script>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, message } from '../../api'

const { action, folders } = defineProps<{ action: FolderAction; folders: Folder[] }>()
const emit = defineEmits<{ cancel: []; saved: [notice: string] }>()
const dialog = ref<HTMLDialogElement>()
const nameInput = ref<HTMLInputElement>()
const name = ref(action.kind === 'rename' ? action.folder.name : '')
const saving = ref(false)
const error = ref('')
const titles = { create: '新建文件夹', rename: '重命名文件夹', delete: '删除文件夹', move: '移动论文' }
const targets = computed(() => {
  if (action.kind !== 'move') return []
  const sources = new Set(action.papers.map(p => p.folder_id))
  return [{ id: null, name: '论文库首页' }, ...folders].filter(f => sources.size > 1 || !sources.has(f.id))
})
const destination = ref<string | null | undefined>(targets.value.length ? undefined : 'new')
const needsName = computed(() => action.kind === 'create' || action.kind === 'rename' ||
  (action.kind === 'move' && destination.value === 'new'))
const submitLabel = computed(() => {
  switch (action.kind) {
    case 'create': return '创建'
    case 'rename': return '保存'
    case 'delete': return '仅删除文件夹'
    case 'move': return needsName.value ? '新建并移入' : '确认移动'
  }
})
const canSave = computed(() => {
  if (saving.value) return false
  if (action.kind === 'move' && destination.value === undefined) return false
  if (action.kind === 'rename' && name.value.trim() === action.folder.name) return false
  return !needsName.value || Boolean(name.value.trim())
})

onMounted(() => {
  dialog.value?.showModal()
  nameInput.value?.select()
})

async function submit() {
  if (!canSave.value) return
  saving.value = true
  error.value = ''
  const trimmed = name.value.trim()
  try {
    let notice: string
    if (action.kind === 'move') {
      const paper_ids = action.papers.map(p => p.id)
      if (destination.value === 'new') {
        await api('/folders', 'POST', { name: trimmed, paper_ids })
      } else {
        await api('/folders/move', 'POST', { paper_ids, folder_id: destination.value })
      }
      const target = targets.value.find(f => f.id === destination.value)?.name ?? trimmed
      notice = `已将 ${paper_ids.length} 篇论文移至「${target}」`
    } else if (action.kind === 'delete') {
      await api('/folders/' + action.folder.id, 'DELETE')
      notice = '文件夹已删除，论文已保留'
    } else if (action.kind === 'rename') {
      await api('/folders/' + action.folder.id, 'PATCH', { name: trimmed })
      notice = '文件夹已重命名'
    } else {
      await api('/folders', 'POST', { name: trimmed })
      notice = '已新建「' + trimmed + '」'
    }
    emit('saved', notice)
  } catch (cause) {
    error.value = message(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="card" aria-labelledby="folder-title" @cancel.prevent="!saving && emit('cancel')">
    <form @submit.prevent="submit">
      <h2 id="folder-title">{{ titles[action.kind] }}</h2>
      <p v-if="action.kind === 'delete'" class="break">
        确定删除「{{ action.folder.name }}」吗？里面的论文会回到论文库首页，译文、阅读进度和收藏都会保留。
      </p>
      <template v-if="action.kind === 'move'">
        <p class="muted break">{{ action.papers.length === 1 ? '「' + action.papers[0].title + '」' : '已选 ' + action.papers.length + ' 篇论文' }}</p>
        <div v-if="targets.length" class="destinations" role="radiogroup" aria-label="移动到">
          <label v-for="target in targets" :key="target.id ?? 'root'" class="check">
            <input v-model="destination" type="radio" name="target" :value="target.id">
            <span class="break">{{ target.name }}</span>
          </label>
          <label class="check"><input v-model="destination" type="radio" name="target" value="new">新建文件夹</label>
        </div>
        <p v-else class="muted">先建一个文件夹，选中的论文会直接移进去。</p>
      </template>
      <label v-if="needsName">文件夹名称
        <input ref="nameInput" v-model="name" required maxlength="60" placeholder="例如，强化学习" autocomplete="off">
      </label>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div class="actions">
        <button type="button" class="secondary" :disabled="saving" @click="emit('cancel')">取消</button>
        <button type="submit" :class="action.kind === 'delete' ? 'delete' : 'primary'" :disabled="!canSave">
          {{ submitLabel }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
dialog.card { width: min(420px, 92vw); padding: clamp(16px, 5vw, 26px); }
dialog::backdrop { background: var(--color-overlay); }
form { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.actions { justify-content: flex-end; }
.destinations { max-height: 35dvh; overflow: auto; border: 1px solid var(--line); border-radius: 12px; }
.check { cursor: pointer; padding: 11px; font-weight: 500; }
.check + .check { border-top: 1px solid var(--line); }
.check:hover, .check:has(input:checked) { background: var(--soft); }
.check input { margin: 0; accent-color: var(--color-primary); flex: none; width: 17px; height: 17px; }
button.delete { background: var(--color-danger); color: var(--color-on-danger); }
</style>
