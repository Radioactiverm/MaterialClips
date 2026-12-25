import { svelte } from '@sveltejs/vite-plugin-svelte'
export default {
  plugins: [svelte()],
  build: { outDir: '../server/static', emptyOutDir: true },
  server: { proxy: { '/api': 'http://localhost:8099', '/media': 'http://localhost:8099' } },
}
