<script setup lang="ts">
defineProps<{ currentVersion?: string }>()

// 新版本放在最前面，目录和正文共用这份记录。当前版本由设置接口提供。
const releases = [
  {
    version: '2.0.1',
    date: '2026-12-14',
    title: '论文文件夹、翻译进度与多账号',
    changes: [
      { label: '论文整理', text: '可新建、重命名文件夹，单篇或批量移动论文。删除文件夹后，论文会回到论文库首页。' },
      { label: '翻译进度', text: '按论文篇数统计进度，显示每篇论文的当前阶段和耗时。翻译失败时可查看最后停留的阶段。' },
      { label: '失败重试', text: '重试的论文保留在原上传批次。展开「处理详情」可查看历次处理结果和失败原因。' },
      { label: '后台翻译', text: '多篇 PDF 上传完成后即可关闭网页。只要服务保持运行，后台就会继续翻译。' },
      { label: '独立账号', text: '凭注册口令创建账号，每个账号都有独立的论文库和单词本。可在设置中注销自己的账号。' },
    ],
  },
  {
    version: '2.0.0',
    date: '2026-12-11',
    title: 'Paper Reader 2.0 首版',
    changes: [
      { label: '全文翻译', text: '一次上传多篇 PDF，按顺序翻译。译文就绪后即可在网页阅读，无需等待 PDF 生成。' },
      { label: '双语阅读', text: '可切换原文、译文和中英对照模式，也可下载单语或双语 PDF。' },
      { label: '单词复习', text: '阅读时可收藏英文单词，在单词本中管理生词并进行每日复习。' },
      { label: '账号登录', text: '注册所有者账号后，登录即可访问论文库和单词本。' },
    ],
  },
].map(release => ({ ...release, id: 'release-' + release.version }))
</script>

<template>
  <section id="changelog" class="card panel release-notes" aria-labelledby="release-heading" tabindex="-1">
    <header class="section-head">
      <h2 id="release-heading">
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
             stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M3 11a9 9 0 1 1 2.6 7.4M3 5v6h6M12 7v5l3 2" />
        </svg>
        更新日志
      </h2>
      <nav aria-label="版本目录">
        <RouterLink v-for="release in releases" :key="release.id"
                    :to="'#' + release.id" custom v-slot="{ href, navigate }">
          <a :href="href" :aria-current="$route.hash === '#' + release.id ? 'location' : undefined"
             @click="navigate">v{{ release.version }}</a>
        </RouterLink>
      </nav>
    </header>
    <article v-for="release in releases" :id="release.id" :key="release.id"
             :class="{ selected: $route.hash === '#' + release.id }"
             :aria-labelledby="'title-' + release.id" tabindex="-1">
      <div class="release-meta">
        <time :datetime="release.date">{{ release.date }}</time>
        <span v-if="currentVersion === release.version" class="pill new">当前版本</span>
      </div>
      <div>
        <h3 :id="'title-' + release.id">
          <RouterLink :to="'#' + release.id" aria-current="false">v{{ release.version }}</RouterLink>
          {{ release.title }}
        </h3>
        <ul>
          <li v-for="change in release.changes" :key="change.label">
            <strong>{{ change.label }}</strong>
            <span>{{ change.text }}</span>
          </li>
        </ul>
      </div>
    </article>
  </section>
</template>

<style scoped>
.release-notes { container-type: inline-size; }
.section-head, h2, nav, h3 { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.release-notes .section-head { margin-bottom: 0; padding-bottom: 16px; }
svg, nav a { color: var(--orange); }
nav { width: auto; overflow: visible; gap: 4px; }
nav a { padding: 7px 11px; font-variant-numeric: tabular-nums; }
nav a:hover, nav a[aria-current] { background: var(--soft); text-decoration: none; }
article {
  display: grid;
  grid-template-columns: 9rem minmax(0, 1fr);
  gap: 18px;
  border-top: 1px solid var(--line);
  padding-block: 24px;
}
article:last-child { padding-bottom: 0; }
.release-meta { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; }
time { position: relative; color: var(--muted); font-weight: 600; font-variant-numeric: tabular-nums; line-height: 1.75; }
.selected time { color: var(--orange); }
.selected time::before {
  content: '';
  position: absolute;
  inset: 3px auto 3px -10px;
  width: 4px;
  border-radius: var(--radius-pill);
  background: var(--yellow);
}
h3 { margin: 0; font-size: 1.15rem; line-height: 1.5; overflow-wrap: anywhere; }
ul { list-style: none; padding: 0; margin: 14px 0 0; display: grid; gap: 10px; }
li { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 16px; line-height: 1.75; }
li span { color: var(--color-text-secondary); text-wrap: pretty; }
.release-notes:focus-visible, article:focus-visible { outline: 2px solid var(--color-focus-ring); outline-offset: 5px; }
@container (max-width: 720px) {
  article { grid-template-columns: minmax(0, 1fr); gap: 8px; padding-block: 18px; }
  .release-meta { flex-direction: row; flex-wrap: wrap; align-items: center; font-size: .9rem; }
}
@container (max-width: 440px) {
  li { display: block; }
  strong { margin-right: .65em; }
  h3 { gap: 4px 8px; font-size: 1.05rem; }
}
</style>
