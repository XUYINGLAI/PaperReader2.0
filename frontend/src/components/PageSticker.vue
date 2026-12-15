<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ name: string; compact?: boolean }>()
const stickers: Record<string, { photo: number; caption: string }> = {
  home: { photo: 5, caption: '一起读一会儿' },
  upload: { photo: 3, caption: '给你打打气' },
  library: { photo: 2, caption: '喜欢的论文都在这儿' },
  tasks: { photo: 1, caption: '慢慢来，我陪你' },
  words: { photo: 4, caption: '把喜欢的词收起来' },
  word: { photo: 4, caption: '记住一点点，也很好' },
  review: { photo: 6, caption: '读累了就歇一会儿' },
  settings: { photo: 2, caption: '调成你喜欢的样子' },
  reader: { photo: 6, caption: '陪你安静读书' },
}
const sticker = computed(() => stickers[props.name])
</script>

<template>
  <figure v-if="sticker" class="page-sticker" :class="{ 'page-sticker--compact': compact }"
          :title="compact ? sticker.caption : undefined" :aria-hidden="compact || undefined">
    <img :src="`/stickers/lulu-snow-${sticker.photo}.jpg`" alt="" width="110" height="110"
         decoding="async" draggable="false">
    <figcaption v-if="!compact">{{ sticker.caption }}</figcaption>
  </figure>
</template>
