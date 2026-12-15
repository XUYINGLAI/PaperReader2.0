export type Mastery = 'new' | 'learning' | 'mastered'

export interface Folder {
  id: string
  name: string
}

export interface Paper {
  id: string
  folder_id: string | null
  title: string
  original_filename: string
  created_at: string
  translation_status: string
  translation_progress: number
  current_stage: string
  page_count: number
  reading_page: number
  last_read_at: string | null
  has_translation: boolean
  has_dual: boolean
  has_glossary: boolean
  has_document: boolean
  pdf_diagnostic: boolean
  word_count?: number
  reading_percent?: number
  task?: Task | null
}

export interface Task {
  id: string
  status: 'queued' | 'running' | 'failed' | 'cancelled' | 'completed'
  reading_ready: boolean
  pdf_ready: boolean
  progress: number
  current_stage: string
  error_message: string | null
  peak_memory_mib: number | null
  stage_history?: { name: string; started_at: string }[]
}

export interface Options {
  model: string
  target: string
  pages: string | null
  extract_terms: boolean
  translate_tables: boolean
  alternating: boolean
}

export interface Settings {
  model: string
  target: string
  source: string
  configured: boolean
  provider: string
  max_upload_mb: number
  version: string
}

export interface Example {
  id: number
  paper_id: string | null
  paper_title: string
  page_number: number
  original_sentence: string
  translated_sentence: string
  context: string
  block_id?: string | null
  section_title?: string | null
}

export interface Word {
  id: number
  word: string
  phonetic: string
  part_of_speech: string
  definition_zh: string
  definition_en: string
  domain: string
  notes: string
  mastery_status: Mastery
  created_at: string
  next_review_at: string
  examples?: Example[]
}

export interface Stats {
  due: number
  mastered: number
  total: number
  saved_today: number
  streak: number
}

export const masteryLabels = { new: '新词', learning: '学习中', mastered: '已掌握' }
export const statusLabels: Record<string, string> = {
  queued: '等待中', uploaded: '待翻译', running: '翻译中', completed: '已翻译', failed: '翻译失败', cancelled: '已取消',
}

export function fileUrl(id: string, kind: 'original' | 'mono' | 'dual', download = false) {
  return `/api/papers/${id}/files/${kind}${download ? '?download=true' : ''}`
}

export function dateLabel(iso: string) {
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'medium' })
    .format(new Date(iso))
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : '操作失败，请重试'
}

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const form = data instanceof FormData
  const response = await fetch(`/api${path}`, {
    method,
    headers: data !== undefined && !form ? { 'Content-Type': 'application/json' } : undefined,
    body: data === undefined ? undefined : form ? data : JSON.stringify(data),
  })
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event('paper-reader-session-ended'))
    }
    const body = await response.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' ? body.detail :
      Array.isArray(body.detail) ? '请检查输入内容及其长度' : `请求失败（${response.status}）`
    throw new Error(detail)
  }
  return response.status === 204 ? undefined as T : response.json()
}

