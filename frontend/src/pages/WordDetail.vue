<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, dateLabel, masteryLabels, message, type Example, type Word } from '../api'
import { useReader } from '../store'
import TitleBlock from '../components/TitleBlock.vue'

const id = String(useRoute().params.id)
const router = useRouter()
const store = useReader()
const word = ref<Word>()
const busy = ref(false)
const error = ref('')
const editingId = ref<number | null>(null)
const rowDraft = ref({ original_sentence: '', translated_sentence: '' })
const labels = [
  ['phonetic', '音标'], ['part_of_speech', '词性'], ['domain', '专业领域'],
] as const
const examples = computed(() => word.value?.examples ?? [])

onMounted(async () => {
  try { word.value = await api<Word>(`/words/${id}`) }
  catch (cause) { error.value = message(cause) }
})

async function save() {
  if (!word.value) return
  busy.value = true
  error.value = ''
  try {
    const { phonetic, part_of_speech, domain, definition_zh, definition_en, notes, mastery_status } = word.value
    word.value = await api<Word>(`/words/${id}`, 'PATCH',
      { phonetic, part_of_speech, domain, definition_zh, definition_en, notes, mastery_status })
    store.notify('单词已保存')
  } catch (cause) { error.value = message(cause) }
  finally { busy.value = false }
}

async function enrich() {
  busy.value = true
  error.value = ''
  try {
    word.value = await api<Word>(`/words/${id}/enrich`, 'POST')
    store.notify('已查询词典信息')
  } catch (cause) { error.value = message(cause) }
  finally { busy.value = false }
}

function editExample(example: Example) {
  editingId.value = example.id
  rowDraft.value = { original_sentence: example.original_sentence, translated_sentence: example.translated_sentence }
}

async function saveExample(example: Example) {
  try {
    Object.assign(example, await api<Example>(`/words/${id}/examples/${example.id}`, 'PATCH', rowDraft.value))
    editingId.value = null
    store.notify('例句已保存')
  } catch (cause) { error.value = message(cause) }
}

async function remove() {
  if (!window.confirm(`删除「${word.value?.word}」和它的例句？`)) return
  try {
    await api(`/words/${id}`, 'DELETE')
    store.notify('单词已删除')
    await router.push('/words')
  } catch (cause) { error.value = message(cause) }
}
</script>
<template>
  <RouterLink class="back" to="/words">← 返回单词本</RouterLink>
  <TitleBlock :title="word?.word || '单词详情'" :text="word ? `收藏于 ${dateLabel(word.created_at)} · 下次复习 ${dateLabel(word.next_review_at)}` : undefined" image="word" />
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <template v-if="word">
    <form class="card panel form-grid" @submit.prevent="save">
      <label v-for="([field, label]) in labels" :key="field">{{ label }} <input v-model="word[field]" :maxlength="field === 'phonetic' ? 150 : 100"></label>
      <label>掌握状态 <select v-model="word.mastery_status"><option v-for="(label, value) in masteryLabels" :key="value" :value="value">{{ label }}</option></select></label>
      <label>中文释义 <textarea v-model="word.definition_zh" maxlength="2500" rows="3" /></label>
      <label>英文解释 <textarea v-model="word.definition_en" maxlength="2500" rows="3" /></label>
      <label class="full">个人笔记 <textarea v-model="word.notes" maxlength="5000" rows="3" /></label>
      <div class="actions full"><button class="primary" :disabled="busy">保存修改</button>
        <button class="secondary" type="button" :disabled="busy" @click="enrich">用 DeepSeek 补全</button>
        <button class="link-button danger" type="button" :disabled="busy" @click="remove">删除单词</button></div>
    </form>
    <section class="card panel"><h2>来源与例句</h2>
      <p v-if="!examples.length" class="muted">这个单词还没有关联例句。</p>
      <article v-for="example in examples" :key="example.id" class="example">
        <div class="section-head">
          <RouterLink v-if="example.paper_id" :to="{ path: `/reader/${example.paper_id}`, query: { page: example.page_number || undefined, block: example.block_id || undefined } }">
            {{ example.paper_title }}<span v-if="example.page_number"> · 第 {{ example.page_number }} 页</span>
          </RouterLink>
          <strong v-else>{{ example.paper_title || '手动添加' }}</strong>
          <button class="link-button" @click="editExample(example)">编辑例句</button>
        </div>
        <form v-if="editingId === example.id" class="form-grid" @submit.prevent="saveExample(example)">
          <label>原文例句 <textarea v-model="rowDraft.original_sentence" maxlength="4000" /></label>
          <label>中文译文 <textarea v-model="rowDraft.translated_sentence" maxlength="4000" /></label>
          <div class="actions"><button class="primary compact">保存例句</button><button class="secondary compact" type="button" @click="editingId = null">取消</button></div>
        </form>
        <template v-else><p v-if="example.original_sentence">{{ example.original_sentence }}</p>
          <p v-if="example.translated_sentence" class="muted">{{ example.translated_sentence }}</p>
          <p v-if="example.context && !example.original_sentence" class="muted">{{ example.context }}</p></template>
      </article>
    </section>
  </template>
</template>

