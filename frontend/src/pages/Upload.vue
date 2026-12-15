<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, message, type Paper } from '../api'
import { useReader } from '../store'
import TitleBlock from '../components/TitleBlock.vue'
import DropZone from '../components/upload/DropZone.vue'

const reader = useReader()
const busy = ref(false)
const error = ref('')
const result = ref<{ batch_id: string | null; items: {paper: Paper; reused: boolean}[]; errors: {filename: string; message: string}[] }>()

onMounted(async () => { try { await reader.loadSettings() } catch (cause) { error.value = message(cause) } })

async function upload(files: File[]) {
  if (!files.length || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const form = new FormData()
    files.forEach(file => form.append('files', file))
    result.value = await api('/papers', 'POST', form)
  } catch (cause) { error.value = message(cause) }
  finally { busy.value = false }
}
</script>

<template>
  <TitleBlock title="上传论文" text="选好 PDF 后自动进入全文翻译队列。" image="upload" />
  <div class="card panel">
    <DropZone :max-pdf-mb="reader.settings?.max_upload_mb || 50" :disabled="busy" @files="upload" />
    <p v-if="busy" role="status">正在上传这一批论文…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </div>
  <section v-if="result" class="card panel">
    <h2>本次上传</h2>
    <p v-for="(row,index) in result.items" :key="row.paper.id + index">
      {{ row.paper.original_filename }} · {{ row.reused ? '已存在，复用原记录' : '已加入队列' }}
      <RouterLink v-if="row.paper.has_document" :to="'/reader/' + row.paper.id">打开阅读器</RouterLink>
    </p>
    <p v-for="row in result.errors" :key="row.filename" class="error">{{ row.filename }} · {{ row.message }}</p>
    <RouterLink class="button primary" :to="{path:'/tasks',query:result.batch_id ? { batch: result.batch_id } : {}}">查看翻译任务</RouterLink>
  </section>
</template>

