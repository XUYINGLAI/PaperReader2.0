<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, masteryLabels, message, type Word } from '../api'
import { useReader } from '../store'
import TitleBlock from '../components/TitleBlock.vue'

const store = useReader()
const words = ref<Word[]>()
const filters = ref<{ parts: string[]; domains: string[] }>({ parts: [], domains: [] })
const showAdd = ref(false)
const adding = ref(false)
const error = ref('')
const paperOptions = ref<{id:string;title:string}[]>([])
const route = useRoute()
const query = ref({ paper_id: typeof route.query.paper === 'string' ? route.query.paper : '', q: '', pos: '', domain: '', mastery: '', order: 'newest' })
const draft = ref({ word: '', definition_zh: '', part_of_speech: '', domain: '' })

async function search() {
  error.value = ''
  try {
    const values = Object.entries(query.value).filter(([, value]) => value)
    words.value = await api<Word[]>(`/words?${new URLSearchParams(values)}`)
    filters.value = await api('/words/filter-options')
  } catch (cause) { error.value = message(cause) }
}
onMounted(async () => { await search(); paperOptions.value = await api<{id:string;title:string}[]>('/papers').catch(() => []) })

async function add() {
  adding.value = true
  try {
    const saved = await api<Word>('/words', 'POST', draft.value)
    showAdd.value = false
    draft.value = { word: '', definition_zh: '', part_of_speech: '', domain: '' }
    await search()
    store.notify(`已收藏 ${saved.word}`)
  } catch (cause) { error.value = message(cause) }
  finally { adding.value = false }
}
</script>
<template>
  <TitleBlock title="单词本" text="收藏论文里的术语，整理自己的释义和例句。" image="words" />
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <form class="card filterbar" @submit.prevent="search">
    <input v-model="query.q" placeholder="搜索英文或中文释义" aria-label="搜索单词">
    <select v-model="query.pos" aria-label="词性"><option value="">全部词性</option>
      <option v-for="part in filters.parts" :key="part">{{ part }}</option></select>
    <select v-model="query.domain" aria-label="领域"><option value="">全部领域</option>
      <option v-for="domain in filters.domains" :key="domain">{{ domain }}</option></select>
    <select v-model="query.paper_id" aria-label="来源论文"><option value="">全部论文</option>
      <option v-for="paper in paperOptions" :key="paper.id" :value="paper.id">{{ paper.title }}</option></select>
    <select v-model="query.mastery" aria-label="掌握程度"><option value="">掌握程度</option>
      <option v-for="(label, value) in masteryLabels" :key="value" :value="value">{{ label }}</option></select>
    <select v-model="query.order" aria-label="收藏排序"><option value="newest">最新收藏</option><option value="oldest">最早收藏</option></select>
    <button class="secondary">搜索</button>
    <button class="primary" type="button" @click="showAdd = !showAdd">{{ showAdd ? '关闭表单' : '＋ 添加单词' }}</button>
  </form>
  <form v-if="showAdd" class="card panel form-grid" @submit.prevent="add">
    <label>英文单词 <input v-model.trim="draft.word" required maxlength="160"></label>
    <label>中文释义 <input v-model="draft.definition_zh" maxlength="2500"></label>
    <label>词性 <input v-model.trim="draft.part_of_speech" maxlength="100"></label>
    <label>领域 <input v-model.trim="draft.domain" maxlength="100"></label>
    <div><button class="primary" :disabled="adding">保存单词</button></div>
  </form>
  <div v-if="words?.length" class="tile-grid">
    <RouterLink v-for="word in words" :key="word.id" :to="`/words/${word.id}`" class="card word-card">
      <div class="section-head"><span class="pill" :class="word.mastery_status">{{ masteryLabels[word.mastery_status] }}</span><span class="muted">{{ word.domain }}</span></div>
      <h2>{{ word.word }}</h2>
      <p class="muted">{{ [word.phonetic, word.part_of_speech].filter(Boolean).join(' · ') }}</p>
      <p>{{ word.definition_zh || '待补充释义' }}</p>
    </RouterLink>
  </div>
  <div v-else-if="words" class="card empty">没有符合条件的单词。</div>
</template>

