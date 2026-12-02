import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发时 5173 → 后端 8000；打包后由 FastAPI 直接托管 dist，同端口。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
  build: { outDir: "dist" },
});
