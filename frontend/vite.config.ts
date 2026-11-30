/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    environment: 'jsdom',
    dir: 'src',
    setupFiles: ['./src/test/setup.ts'],
    // Tests never depend on a local .env: the API base URL is fixed so MSW handlers can match it.
    env: { VITE_API_URL: 'http://localhost:8000/api/v1' },
    // Tests assert on semantics and accessibility, not on styles; jsdom has no
    // layout engine, so stylesheets are not processed.
    css: false,
    restoreMocks: true,
  },
});
