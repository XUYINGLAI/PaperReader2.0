<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, fileUrl, message } from '../api'
import { useReader } from '../store'
import PageSticker from '../components/PageSticker.vue'
import ReaderLayout from '../components/reader/ReaderLayout.vue'
import ReaderToolbar from '../components/reader/ReaderToolbar.vue'
import WordPopover from '../components/reader/WordPopover.vue'
import OutlineSidebar from '../components/reader/OutlineSidebar.vue'
import BlockRenderer from '../components/reader/BlockRenderer.vue'
import FigureBlock from '../components/reader/FigureBlock.vue'
import { useWordSelection } from '../composables/useWordSelection.js'

const route = useRoute()
const router = useRouter()
const store = useReader()
const id = String(route.params.id)
const paper = ref(null)
const documentData = ref(null)
const terms = ref([])
const loading = ref(true)
const error = ref('')
const layout = ref(null)
const root = ref(null)
const article = ref(null)
const scroller = computed(() => layout.value?.mainEl || null)
const savedMode = localStorage.getItem('paper-reading-mode')
const mode = ref(['original', 'translation', 'bilingual'].includes(savedMode) ? savedMode : 'bilingual')
const layoutPreference = ref(localStorage.getItem('paper-reading-layout') === 'stacked' ? 'stacked' : 'side')
const mainWidth = ref(0)
const canSide = computed(() => mainWidth.value >= 680)
const effectiveLayout = computed(() => canSide.value ? layoutPreference.value : 'stacked')
const font = ref(Math.max(15, Math.min(22, Number(localStorage.getItem('paper-reading-font')) || 16)))
const outline = ref(window.innerWidth >= 1024)
const position = ref(null)
const percent = ref(0)
const selected = ref(null)
const lookup = ref(null)
const lookupPending = ref(false)
let saveTimer
let frame
let anchorNodes = []
let resizeObserver
let disposed = false
let statusTimer
let glossaryLoaded = false

const sourceUrl = fileUrl(id, 'original')
const sections = computed(() => (documentData.value?.sections || []).map((section, index) => ({
  ...section,
  title: mode.value === 'original' ? section.title_original : section.title_translation || section.title_original,
  order_index: index,
})))
const blocks = computed(() => (documentData.value?.blocks || []).map(block => {
  const figure = block.asset ? {
    url: `/api/papers/${id}/assets/${block.asset.split('/').pop()}`,
    extraction_status: 'ready',
    page_number: block.page_number,
    width: block.bbox?.[2] - block.bbox?.[0],
    height: block.bbox?.[3] - block.bbox?.[1],
  } : null
  return { ...block, figure }
}))
const activeSection = computed(() => position.value?.section_id || '')
const paperForToolbar = computed(() => paper.value ? {
  ...paper.value,
  display_status: paper.value.has_document ? 'ready' : undefined,
} : null)

function locate(blockId) {
  const target = documentData.value?.block_aliases?.[blockId] || blockId
  return scroller.value?.querySelector(`[data-block-id="${CSS.escape(target)}"]`)
}

function refreshAnchors() {
  anchorNodes = Array.from(scroller.value?.querySelectorAll('[data-block-id]') || [])
    .filter(node => node.offsetHeight)
}

function firstVisibleBlock(threshold) {
  let low = 0
  let high = anchorNodes.length
  while (low < high) {
    const mid = (low + high) >> 1
    if (anchorNodes[mid].getBoundingClientRect().bottom > threshold) high = mid
    else low = mid + 1
  }
  return anchorNodes[Math.min(low, anchorNodes.length - 1)]
}

async function keepAnchor(change) {
  const anchor = position.value?.id
  const offset = anchor && locate(anchor)?.getBoundingClientRect().top
  change()
  await nextTick()
  refreshAnchors()
  const element = anchor && visibleAnchor(locate(anchor))
  if (element && typeof offset === 'number' && scroller.value) {
    scroller.value.scrollTop += element.getBoundingClientRect().top - offset
  }
}

function visibleAnchor(element) {
  if (!element) return null
  if (element.offsetHeight) return element
  let next = element.nextElementSibling
  while (next && !next.offsetHeight) next = next.nextElementSibling
  if (next?.hasAttribute('data-block-id')) return next
  let previous = element.previousElementSibling
  while (previous && !previous.offsetHeight) previous = previous.previousElementSibling
  return previous
}

function savePosition(keepalive = false) {
  const block = position.value
  if (!block || !scroller.value) return
  const body = { page: block.page_number, block_id: block.id, section_id: block.section_id,
    percent: percent.value, scroll_top: scroller.value.scrollTop }
  if (keepalive) {
    fetch(`/api/papers/${id}/progress`, { method: 'PUT', keepalive: true,
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(() => {})
  } else {
    api(`/papers/${id}/progress`, 'PUT', body).catch(() => {})
  }
}

function handleScroll() {
  if (!scroller.value || frame) return
  frame = requestAnimationFrame(() => {
    frame = 0
    const el = scroller.value
    if (!el) return
    const top = el.getBoundingClientRect().top + 90
    if (!anchorNodes.length) refreshAnchors()
    const leading = firstVisibleBlock(top)
    if (leading) position.value = blocks.value.find(block => block.id === leading.dataset.blockId)
    const maximum = el.scrollHeight - el.clientHeight
    percent.value = maximum > 0 ? Math.min(100, Math.max(0, el.scrollTop / maximum * 100)) : 100
    clearTimeout(saveTimer)
    saveTimer = setTimeout(savePosition, 400)
  })
}

function jump(section) {
  const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
  visibleAnchor(locate(section.id))?.scrollIntoView({ block: 'start', behavior })
  if (window.innerWidth < 1024) outline.value = false
  handleScroll()
}

function changeMode(next) {
  keepAnchor(() => { mode.value = next; localStorage.setItem('paper-reading-mode', next) })
}

function changeLayout(next) {
  if (next === layoutPreference.value) return
  keepAnchor(() => {
    layoutPreference.value = next
    localStorage.setItem('paper-reading-layout', next)
  })
}

function changeFont(delta) {
  keepAnchor(() => {
    font.value = Math.max(15, Math.min(22, font.value + delta))
    localStorage.setItem('paper-reading-font', String(font.value))
  })
}

function openPdf({ page } = {}) {
  window.open(sourceUrl + (page ? '#page=' + page : ''), '_blank', 'noopener')
}

async function load() {
  try {
    const updated = await api(`/papers/${id}`)
    if (disposed) return
    paper.value = updated
    if (updated.has_document && !documentData.value) {
      const [doc, progress] = await Promise.all([
        api(`/papers/${id}/document`),
        api(`/papers/${id}/progress`),
      ])
      if (disposed) return
      documentData.value = doc
      error.value = ''
      loading.value = false
      await nextTick()
      refreshAnchors()
      const target = String(route.query.block || progress.block_id || '')
      const page = Number(route.query.page || 0)
      const initial = target ? locate(target) : page ? locate(blocks.value.find(block => block.page_number >= page)?.id || '') : null
      if (initial) visibleAnchor(initial)?.scrollIntoView({ block: 'start' })
      else if (scroller.value) scroller.value.scrollTop = progress.scroll_top
      handleScroll()
    }
    if (updated.has_glossary && !glossaryLoaded) {
      const glossary = await api(`/papers/${id}/glossary`)
      if (disposed) return
      terms.value = glossary
      glossaryLoaded = true
    }
  } catch (err) {
    if (!documentData.value) error.value = message(err)
  } finally {
    loading.value = false
    if (!disposed && ['queued', 'running'].includes(paper.value?.translation_status)) {
      statusTimer = setTimeout(load, 1200)
    }
  }
}

onMounted(() => {
  const element = scroller.value
  if (element) {
    resizeObserver = new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width
      if ((width >= 680) !== canSide.value) keepAnchor(() => { mainWidth.value = width })
      else mainWidth.value = width
    })
    if (article.value) resizeObserver.observe(article.value)
    element.addEventListener('scroll', handleScroll, { passive: true })
  }
  window.addEventListener('pagehide', onHide)
  load()
})
function onHide() { savePosition(true) }
onBeforeUnmount(() => {
  disposed = true
  resizeObserver?.disconnect()
  clearTimeout(saveTimer)
  clearTimeout(statusTimer)
  if (frame) cancelAnimationFrame(frame)
  savePosition(true)
  scroller.value?.removeEventListener('scroll', handleScroll)
  window.removeEventListener('pagehide', onHide)
})

function sentenceFor(block, word) {
  const text = block?.original_text || ''
  const parts = [...new Intl.Segmenter('en', { granularity: 'sentence' }).segment(text)]
  return (parts.find(item => item.segment.toLowerCase().includes(word.toLowerCase()))?.segment || text).trim()
}

async function handleWord({ word, blockId, rect }) {
  const block = blocks.value.find(row => row.id === blockId)
  if (!block?.original_text) return
  selected.value = { word, blockId, rect }
  lookup.value = null
  lookupPending.value = true
  try {
    const values = await api(`/words?q=${encodeURIComponent(word)}`)
    if (selected.value?.word === word && selected.value?.blockId === blockId) {
      lookup.value = values.find(row => row.word.toLowerCase() === word.toLowerCase()) || null
    }
  } catch {
    // 查词失败时，仍可收藏原文例句。
  } finally {
    if (selected.value?.word === word) lookupPending.value = false
  }
}

useWordSelection({ containerRef: scroller, enabled: () => Boolean(documentData.value) && mode.value !== 'translation',
  onSelect: handleWord })
const collecting = ref(false)
const wordEntry = computed(() => lookup.value ? {
  ...lookup.value, meaning_zh: lookup.value.definition_zh,
  definition_status: lookup.value.definition_zh ? 'ready' : 'pending',
} : null)
const wordPreview = computed(() => {
  if (!selected.value) return null
  const { word, blockId } = selected.value
  const block = blocks.value.find(row => row.id === blockId)
  return {
    word, meaning_zh: terms.value.find(item => item.term.toLowerCase() === word.toLowerCase())?.meaning,
    example_sentence: sentenceFor(block, word),
  }
})

async function saveWord(word, blockId, meaning = '') {
  const block = blocks.value.find(row => row.id === blockId)
  const section = sections.value.find(entry => entry.id === block?.section_id)
  const payload = { word, definition_zh: meaning || lookup.value?.definition_zh || '',
    example: { paper_id: id, page_number: block?.page_number, block_id: block?.id,
      section_title: section?.title, original_sentence: sentenceFor(block, word),
      translated_sentence: (block?.translated_text || '').slice(0, 4000),
      context: '网页阅读；译文为对应段落。' } }
  const record = await api('/words', 'POST', payload)
  store.notify(`已收藏 ${word}`)
  selected.value = null
  return record
}

async function saveSelected(enrich = false) {
  if (!selected.value || collecting.value) return
  const { word, blockId } = selected.value
  collecting.value = true
  try {
    const meaning = terms.value.find(item => item.term.toLowerCase() === word.toLowerCase())?.meaning
    const record = await saveWord(word, blockId, meaning)
    if (enrich) {
      await api(`/words/${record.id}/enrich`, 'POST')
      await router.push(`/words/${record.id}`)
    }
  } catch (err) { store.notify(message(err)) }
  finally { collecting.value = false }
}

async function toggleSelected() {
  if (!lookup.value) return saveSelected()
  const { id: wordId, word } = lookup.value
  if (collecting.value || !window.confirm(`取消收藏「${word}」？`)) return
  collecting.value = true
  try {
    await api(`/words/${wordId}`, 'DELETE')
    lookup.value = null
    store.notify(`已取消收藏 ${word}`)
  } catch (err) { store.notify(message(err)) }
  finally { collecting.value = false }
}

const defining = ref(false)
async function defineSelected() {
  if (!lookup.value || defining.value) return
  const { id: wordId } = lookup.value
  defining.value = true
  try {
    const entry = await api(`/words/${wordId}/enrich`, 'POST')
    if (lookup.value?.id === wordId) lookup.value = entry
  } catch (err) { store.notify(message(err)) }
  finally { defining.value = false }
}

async function saveGlossary(term) {
  try { await saveWord(term.term, null, term.meaning) }
  catch (err) { store.notify(message(err)) }
}

async function retry() {
  try {
    await api(`/papers/${id}/translate`, 'POST')
    await router.push('/tasks')
  } catch (err) { store.notify(message(err)) }
}

function fullscreen() {
  if (window.document.fullscreenElement) window.document.exitFullscreen()?.catch(() => {})
  else root.value?.requestFullscreen?.().catch(() => store.notify('浏览器未能进入全屏'))
}
</script>

<template>
  <div ref="root" class="structured-reader" :class="{ 'outline-collapsed': !outline }"
       :style="{ '--reader-size': font + 'px' }" @keydown.esc="selected = null">
    <ReaderLayout ref="layout" v-model:outline-open="outline">
      <template #toolbar>
        <ReaderToolbar :paper="paperForToolbar" :mode="mode" :layout="effectiveLayout" :can-side="canSide"
          :font-size="font" :percent="percent" :file-url="sourceUrl" :pdf-page="position?.page_number"
          :translating="!paper?.has_document && paper?.translation_status === 'running'"
          @back="router.push({ path: '/library', query: { folder: paper?.folder_id || undefined } })" @toggle-outline="outline = !outline"
          @mode-change="changeMode" @layout-change="changeLayout" @font-decrease="changeFont(-1)" @font-increase="changeFont(1)" />
        <div class="reader-actions">
          <button class="compact secondary" @click="outline = !outline">{{ outline ? '收起目录' : '展开目录' }}</button>
          <button class="compact secondary" @click="fullscreen">全屏</button>
          <a v-if="paper?.has_translation" :href="fileUrl(id,'mono',true)">下载译文 PDF{{ paper.pdf_diagnostic ? '（调试版）' : '' }}</a>
          <a v-if="paper?.has_dual" :href="fileUrl(id,'dual',true)">下载双语 PDF{{ paper.pdf_diagnostic ? '（调试版）' : '' }}</a>
          <span v-if="paper?.has_document && !(paper.has_translation && paper.has_dual)" role="status">
            {{ paper.translation_status === 'running' ? '正在生成 PDF' : 'PDF 未就绪' }}
          </span>
          <span v-if="position">原文第 {{ position.end_page_number ? position.page_number + '–' + position.end_page_number : position.page_number }} / {{ paper.page_count }} 页</span>
          <PageSticker name="reader" compact />
        </div>
      </template>
      <template #outline>
        <OutlineSidebar :sections="sections" :current-section-id="activeSection" @select="jump" />
      </template>
      <article ref="article" class="reader-article reader-content">
        <p v-if="loading" role="status">正在打开论文…</p>
        <p v-else-if="error" class="error">{{ error }}</p>
        <div v-else-if="!documentData" class="card panel">
          <h2>{{ paper?.title }}</h2>
          <p>这篇论文目前没有结构化阅读数据。</p>
          <a :href="sourceUrl" target="_blank" rel="noopener">查看原 PDF</a>
          <RouterLink v-if="['queued','running'].includes(paper?.translation_status)" to="/tasks">查看翻译任务</RouterLink>
          <button v-else class="primary" @click="retry">生成阅读数据</button>
        </div>
        <template v-else>
          <div v-for="block in blocks" v-show="mode !== 'translation' || block.translated_text || block.asset"
               :key="block.id" :data-block-id="block.id" class="structure-block">
            <FigureBlock v-if="block.asset" :block="block" :paper-file-url="sourceUrl" @open-pdf="openPdf" />
            <BlockRenderer v-else :block="block.block_type === 'title' ? { ...block, block_type:'heading' } :
              block.block_type === 'abstract' ? { ...block, block_type:'paragraph' } : block"
              :mode="mode" :layout="effectiveLayout" :paper-file-url="sourceUrl" @open-pdf="openPdf" />
          </div>
          <details v-if="terms.length" class="card panel">
            <summary>论文词汇候选 · {{ terms.length }}</summary>
            <ul class="glossary-candidates">
              <li v-for="term in terms" :key="term.term">{{ term.term }} · {{ term.meaning }}
                <button class="compact secondary" @click="saveGlossary(term)">收藏</button></li>
            </ul>
          </details>
        </template>
      </article>
    </ReaderLayout>
    <button v-if="documentData && percent > 4" class="reader-top primary compact"
      @click="scroller?.scrollTo({top:0,behavior:'smooth'})">返回顶部</button>
    <WordPopover v-if="selected" :key="selected.word + selected.blockId"
      :word="selected.word" :anchor-rect="selected.rect" :entry="wordEntry" :item="wordPreview"
      :loading="lookupPending" :collecting="collecting" :defining="defining" @close="selected=null"
      @toggle-collect="toggleSelected" @collect-and-define="saveSelected(true)" @define="defineSelected" />
  </div>
</template>

