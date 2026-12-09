import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  base: './',
  plugins: [vue()],
  css: { postcss: { plugins: [] } },
  build: {
    outDir: '../src/wechat_mcp/assets/web',
    emptyOutDir: true,
    license: { fileName: 'THIRD-PARTY-LICENSES.txt' },
  },
})
