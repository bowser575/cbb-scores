import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Relative base so the build works from any path (GitHub Pages project sites included).
export default defineConfig({
  base: './',
  plugins: [react()],
  // Vite's own default drops Safari before 16.4, which would lose the phone layout on older iPhones.
  build: { target: ['es2020', 'chrome87', 'edge88', 'firefox78', 'safari14'] },
})
