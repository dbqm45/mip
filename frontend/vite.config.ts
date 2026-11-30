import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': process.env.MIP_API_URL ?? 'http://localhost:8000',
      '/health': process.env.MIP_API_URL ?? 'http://localhost:8000',
    },
  },
});
