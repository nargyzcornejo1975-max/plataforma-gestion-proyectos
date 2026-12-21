import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // El navegador habla con una sola dirección; Vite reenvía /api a FastAPI.
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/api': loadEnv(mode, process.cwd(), '').API_URL || 'http://127.0.0.1:8000' } },
}));
