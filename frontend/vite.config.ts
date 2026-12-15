import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

function frontendBuildId() {
  const hash = createHash('sha256')
  function hashPath(path: string) {
    const url = new URL(path, import.meta.url)
    if (statSync(url).isDirectory()) {
      for (const name of readdirSync(url).sort()) {
        hashPath(`${path}/${name}`)
      }
    } else {
      hash.update(path).update('\0').update(readFileSync(fileURLToPath(url))).update('\0')
    }
  }
  for (const path of ['index.html', 'package-lock.json', 'vite.config.ts', 'src', 'public/stickers']) hashPath(path)
  return hash.digest('hex').slice(0, 12)
}

export default defineConfig(({ command }) => {
  const buildId = command === 'build' ? frontendBuildId() : 'dev'
  return {
    define: { 'import.meta.env.VITE_FRONTEND_BUILD': JSON.stringify(buildId) },
    plugins: [vue(), {
      name: 'paper-reader-build-id',
      transformIndexHtml: () => [{ tag: 'meta', attrs: { name: 'paper-reader-build', content: buildId }, injectTo: 'head' }],
      generateBundle() {
        this.emitFile({ type: 'asset', fileName: 'build-info.json', source: JSON.stringify({ id: buildId }) + '\n' })
      },
    }],
    server: { host: '127.0.0.1', port: 5178, strictPort: true,
      proxy: { '/api': { target: 'http://127.0.0.1:8018', changeOrigin: false } } },
  }
})
