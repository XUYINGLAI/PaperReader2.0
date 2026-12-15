import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Settings } from './api'

export const useReader = defineStore('paper-reader', () => {
  const settings = ref<Settings>()
  const notice = ref('')
  let timer: ReturnType<typeof setTimeout>
  async function loadSettings() {
    settings.value = await api<Settings>('/settings')
    return settings.value
  }
  function notify(text: string) {
    notice.value = text
    clearTimeout(timer)
    timer = setTimeout(() => { notice.value = '' }, 3500)
  }
  return { settings, loadSettings, notice, notify }
})

