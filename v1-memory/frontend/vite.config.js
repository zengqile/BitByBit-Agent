import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 每个版本占一个端口段，方便四个版本并排开着对比：
//   v0 8000/5173   v1 8001/5174   v2 8002/5175   v3 8003/5176
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/api": { target: "http://127.0.0.1:8001", changeOrigin: true },
    },
  },
  build: { outDir: "dist" },
});
