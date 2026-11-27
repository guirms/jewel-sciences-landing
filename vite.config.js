import { defineConfig } from "vite";

// Caminhos relativos: o mesmo build funciona na raiz de um domínio ou numa subpasta
// (o GitHub Pages serve o projeto em /jewel-sciences-landing/ até o domínio próprio entrar).
export default defineConfig({
  base: "./",
});
