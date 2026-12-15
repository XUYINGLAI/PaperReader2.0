<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

defineProps<{ label: string; disabled?: boolean }>()
const open = ref(false)
const wrap = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()

function outside(event: Event) {
  if (!wrap.value?.contains(event.target as Node)) open.value = false
}
function close() {
  open.value = false
  trigger.value?.focus({ preventScroll: true })
}
function removeListeners() {
  document.removeEventListener('pointerdown', outside)
  document.removeEventListener('focusin', outside)
}
watch(open, active => {
  if (active) {
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
  } else removeListeners()
})
onBeforeUnmount(removeListeners)
</script>

<template>
  <div ref="wrap" class="menu-wrap" @keydown.esc="close">
    <button ref="trigger" type="button" class="menu-toggle" :aria-label="label" title="更多操作"
            :disabled="disabled" :aria-expanded="open" @click="open = !open">⋯</button>
    <div v-if="open" class="menu-pop" @click="close">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.menu-wrap { position: relative; flex: none; }
button.menu-toggle {
  color: var(--muted); background: transparent; font-size: 1.25rem; padding: 0; min-height: 36px; width: 36px;
}
.menu-pop {
  position: absolute; z-index: 3; inset: 100% 0 auto auto; min-width: 145px; padding: 5px;
  background: var(--white); border: 1px solid var(--line); border-radius: 12px; box-shadow: var(--shadow);
}
.menu-pop :slotted(button) { width: 100%; background: transparent; white-space: nowrap; justify-content: flex-start; }
.menu-pop :slotted(button:hover), .menu-toggle:hover, .menu-toggle[aria-expanded=true] { background: var(--soft); }
</style>
