/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    dir: 'src',
    setupFiles: ['./src/test/setup.ts'],
    // Tests assert on semantics and accessibility, not on styles; jsdom has no
    // layout engine, so stylesheets are not processed.
    css: false,
    restoreMocks: true,
  },
});
