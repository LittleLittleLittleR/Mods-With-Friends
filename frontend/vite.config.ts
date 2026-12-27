import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  // The backend only accepts requests from this address, so don't fall back to another port
  server: { port: 5173, strictPort: true },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/setupTests.ts' },
})
