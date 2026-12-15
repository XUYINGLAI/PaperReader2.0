<script setup lang="ts">
import PageSticker from './PageSticker.vue'
defineProps<{ title: string; text?: string; image: string }>()
</script>
<template>
  <header class="title-block">
    <div><h1>{{ title }}</h1><p v-if="text">{{ text }}</p></div>
    <PageSticker :name="image" />
  </header>
</template>

