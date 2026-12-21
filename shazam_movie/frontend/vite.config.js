import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // Cible du backend FastAPI. Par défaut le port 8000 du README ; surchargeable
  // via VITE_API_TARGET si ce port est déjà pris (ex. http://127.0.0.1:8010).
  const target = env.VITE_API_TARGET || 'http://127.0.0.1:8000'

  return {
    plugins: [react()],
    server: {
      proxy: {
        // Le front appelle /api/... ; Vite relaie vers le backend (aucun CORS en dev).
        '/api': {
          target,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
      },
    },
  }
})
