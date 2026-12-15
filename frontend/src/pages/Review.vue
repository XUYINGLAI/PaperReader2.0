<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, message, type Stats, type Word } from '../api'
import ReviewCard from '../components/review/ReviewCard.vue'
import TitleBlock from '../components/TitleBlock.vue'

type Queue = Stats & { words: Word[] }
const queue = ref<Queue>()
const current = computed(() => queue.value?.words[0])
const example = ref<Word['examples']>()
watch(() => current.value?.id, async (id, _previous, onCleanup) => {
  example.value = undefined
  if (!id) return
  let stale = false
  onCleanup(() => { stale = true })
  const detail = await api<Word>(`/words/${id}`).catch(() => null)
  if (!stale) example.value = detail?.examples
})
const entry = computed(() => current.value && ({
  ...current.value,
  meaning_zh: current.value.definition_zh,
  context_meaning: current.value.definition_en,
  paper_title: example.value?.[0]?.paper_title,
  example_sentence: example.value?.[0]?.original_sentence,
  example_translation: example.value?.[0]?.translated_sentence,
}))
const busy = ref(false)
const error = ref('')
const completed = ref(0)

async function load() {
  try { queue.value = await api<Queue>('/review') }
  catch (cause) { error.value = message(cause) }
}
onMounted(load)

async function rate(result: 'known' | 'fuzzy' | 'unknown') {
  if (!current.value || !queue.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const stats = await api<Stats>(`/review/${current.value.id}`, 'POST', { result })
    queue.value = { ...stats, words: queue.value.words.slice(1) }
    if (!queue.value.words.length && stats.due) await load()
    completed.value++
  } catch (cause) { error.value = message(cause) }
  finally { busy.value = false }
}
</script>
<template>
  <TitleBlock title="每日复习" text="先回想释义，再给自己的记忆打个分。" image="review" />
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <section v-if="queue" class="review-grid">
    <div>
      <p class="muted">今日待复习 {{ queue.due }} 个</p>
      <ReviewCard v-if="entry" :entry="entry" :submitting="busy" @submit="rate" />
      <div v-else class="card review-card">
        <h2>今天的复习已清空</h2><p class="muted">本次已复习 {{ completed }} 个单词。</p>
        <RouterLink class="button secondary" to="/words">回到单词本</RouterLink>
      </div>
    </div>
    <aside class="card panel"><h2>学习记录</h2>
      <dl><dt>已掌握</dt><dd>{{ queue.mastered }} 个</dd>
        <dt>连续学习</dt><dd>{{ queue.streak }} 天</dd>
        <dt>总收藏</dt><dd>{{ queue.total }} 个</dd></dl>
    </aside>
  </section>
</template>

