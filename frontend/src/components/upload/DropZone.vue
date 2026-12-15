<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  maxPdfMb: { type: Number, default: 50 }, disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['files'])
const inputRef = ref(null)
const dragActive = ref(false)
const error = ref('')
const limitsText = computed(() => `支持同时选择或拖入多个 PDF，单份 ≤ ${props.maxPdfMb} MB。`)
function openPicker() { if (!props.disabled) inputRef.value?.click() }
function select(items) {
  if (props.disabled) return
  const files = Array.from(items || [])
  const valid = files.filter(file => /\.pdf$/i.test(file.name) && file.size > 0 && file.size <= props.maxPdfMb * 1024 * 1024)
  error.value = valid.length < files.length ? '部分文件为空、超限或格式不符，已跳过。' : ''
  if (valid.length) emit('files', valid)
}
function onInputChange(event) {
  select(event.target.files)
  event.target.value = ''
}
function onDrop(event) {
  dragActive.value = false
  select(event.dataTransfer?.files)
}

function onDragOver(event) {
  if (props.disabled) return
  event.preventDefault()
  dragActive.value = true
}

function onDragLeave() {
  dragActive.value = false
}

function onKeydown(event) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    openPicker()
  }
}
</script>

<template>
  <div>
    <div
      class="dropzone"
      :class="{ 'is-drag': dragActive, 'is-disabled': disabled }"
      role="button"
      tabindex="0"
      aria-label="选择或拖拽 PDF 文件"
      @click="openPicker"
      @keydown="onKeydown"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop.prevent="onDrop"
    >
      <span class="dropzone-icon" aria-hidden="true">⇪</span>
      <p class="dropzone-title">拖拽文件到此处，或点击选择文件</p>
      <p class="dropzone-hint">{{ limitsText }}</p>
      <input
        ref="inputRef"
        class="visually-hidden"
        type="file"
        accept=".pdf,application/pdf" multiple
        :disabled="disabled"
        @change="onInputChange"
      />
    </div>
    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.dropzone {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  min-height: 200px;
  padding: var(--space-8) var(--space-5);
  border: 2px dashed var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-subtle);
  text-align: center;
  cursor: pointer;
  transition: border-color var(--duration-fast) var(--easing-standard),
    background var(--duration-fast) var(--easing-standard);
}

.dropzone > input[type="file"] {
  inset: 0 auto auto 0;
  width: 1px;
  padding: 0;
  border: 0;
}

.dropzone:hover,
.dropzone.is-drag {
  border-color: var(--color-primary);
  background: var(--color-primary-subtle);
}

.dropzone.is-disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.dropzone-icon {
  font-size: var(--font-size-3xl);
  color: var(--color-primary);
  line-height: 1;
}

.dropzone-title {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
}

.dropzone-hint {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.dropzone-selected {
  margin-top: var(--space-2);
  padding: var(--space-1-5) var(--space-3);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-subtle);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.dropzone-notice {
  margin-top: var(--space-2);
  font-size: var(--font-size-xs);
  color: var(--color-warning);
}
</style>
