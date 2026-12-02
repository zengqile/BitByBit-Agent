import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发时 5173 → 后端 8000；打包后由 FastAPI 直接托管 dist，同端口。
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1", // 绑 IPv4 环回：否则 dev 服务器只监听 ::1，127.0.0.1 打不开
    port: 5173,
    strictPort: true, // 端口被占就直接报错，别偷偷换一个 —— 四个版本要能对号入座
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
  build: { outDir: "dist" },
});
