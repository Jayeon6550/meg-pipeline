import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/ctp-presentation/',
  define: {
    'process.env.NODE_ENV': JSON.stringify('production'),
  },
  plugins: [vue()],
  build: {
    outDir: 'dist/document',
    emptyOutDir: true,
    copyPublicDir: false,
    lib: {
      entry: fileURLToPath(new URL('./document-entry.js', import.meta.url)),
      formats: ['es'],
      fileName: () => 'document.js',
      cssFileName: 'document',
    },
  },
})
