<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, message } from '../api'
import { useReader } from '../store'
import TitleBlock from '../components/TitleBlock.vue'
import ReleaseNotes from '../components/ReleaseNotes.vue'
const reader = useReader()
const error = ref('')
const accountError = ref('')
const accountPassword = ref('')
const confirmed = ref(false)
const deleting = ref(false)
const frontendBuild = import.meta.env.VITE_FRONTEND_BUILD

onMounted(async () => { try { await reader.loadSettings() } catch (cause) { error.value = message(cause) } })

async function deleteAccount() {
  if (deleting.value || !confirmed.value) return
  deleting.value = true
  accountError.value = ''
  try {
    await api('/auth/account', 'DELETE', { password: accountPassword.value, confirm: true })
    window.location.replace('/login')
  } catch (cause) {
    accountError.value = message(cause)
  } finally {
    accountPassword.value = ''
    deleting.value = false
  }
}
</script>
<template>
  <TitleBlock title="设置" text="阅读模式、字号和导航折叠状态保存在当前浏览器中。" image="settings" />
  <p v-if="error" class="error">{{ error }}</p>
  <section v-if="reader.settings" class="card panel">
    <h2>翻译服务</h2>
    <p>DeepSeek Flash · 英文全文翻译为简体中文</p>
    <p>服务凭据{{ reader.settings.configured ? '已配置' : '未配置。请在后端 .env 中配置 DEEPSEEK_API_KEY 并重启' }}。</p>
  </section>
  <section class="card panel" aria-labelledby="account-heading">
    <h2 id="account-heading">账号</h2>
    <details>
      <summary>注销我的账号</summary>
      <p>注销会删除当前账号的论文、译文、单词本和复习记录，并退出所有设备。此操作无法撤销。</p>
      <form class="account-form" @submit.prevent="deleteAccount">
        <label class="account-password">当前登录密码
          <input v-model="accountPassword" type="password" autocomplete="current-password" required maxlength="256">
        </label>
        <label><input v-model="confirmed" type="checkbox" required> 我确认注销自己的账号并删除上述数据</label>
        <button class="secondary" :disabled="!confirmed || deleting" type="submit">
          {{ deleting ? '正在注销…' : '确认注销账号' }}
        </button>
        <p v-if="accountError" class="error" role="alert">{{ accountError }}</p>
      </form>
    </details>
  </section>
  <section class="card panel version-info" aria-labelledby="version-heading">
    <div class="section-head">
      <h2 id="version-heading">版本信息</h2>
      <RouterLink to="#changelog" aria-current="false">查看更新日志 <span aria-hidden="true">↓</span></RouterLink>
    </div>
    <dl>
      <div>
        <dt>应用</dt>
        <dd>Paper Reader 2.0<span v-if="reader.settings?.version"> · v{{ reader.settings.version }}</span></dd>
      </div>
      <div>
        <dt>前端构建</dt>
        <dd><code>{{ frontendBuild }}</code></dd>
      </div>
      <div>
        <dt>第一版完成</dt>
        <dd><time datetime="2026-12-11">2026 年 12 月 11 日</time></dd>
      </div>
      <div>
        <dt>翻译引擎</dt>
        <dd>PDFMathTranslate-next · BabelDOC</dd>
      </div>
      <div>
        <dt>数据存储</dt>
        <dd>论文、译文和单词本由运行 Paper Reader 的主机保存。</dd>
      </div>
    </dl>
  </section>
  <ReleaseNotes :current-version="reader.settings?.version" />
</template>

<style scoped>
.account-form { display: grid; justify-items: start; gap: .75rem; }
.account-password { display: grid; gap: .35rem; }
.account-form p { margin: 0; }
.version-info dl {
  display: grid;
  gap: 8px;
  margin: 12px 0 0;
}
.version-info dl > div {
  display: grid;
  grid-template-columns: 5em minmax(0, 1fr);
  column-gap: 16px;
  align-items: baseline;
}
.version-info dt,
.version-info dd {
  margin: 0;
}
.version-info dd {
  overflow-wrap: anywhere;
}
@media (max-width: 540px) {
  .version-info dl > div { grid-template-columns: minmax(0, 1fr); row-gap: 3px; }
  .version-info dt { font-size: .9rem; }
}
</style>

