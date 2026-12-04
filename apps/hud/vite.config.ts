import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// The HUD is served by the Python backend from `dist/`. It is never opened from the
// filesystem and never talks to anything but the loopback API on the same origin.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    // A fixed asset directory keeps the backend mount simple and predictable.
    assetsDir: 'assets',
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/__tests__/setup.ts'],
    include: ['src/__tests__/**/*.test.ts', 'src/__tests__/**/*.test.tsx'],
  },
});
