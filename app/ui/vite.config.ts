// O dashboard compila para `app/dist`, que é o `assets.directory` do Worker
// (BETA-ARCHITECTURE.md §3.6). O frontend tem o seu próprio package.json e
// lockfile: o pacote do backend continua sem dependências e com os testes a
// correr em `node --test`, sem build.
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../dist',
    emptyOutDir: true,
  },
});
