import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 每个版本占一个端口段，方便四个版本并排开着对比：
//   v0 8000/5173   v1 8001/5174   v2 8002/5175   v3 8003/5176
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1", // 绑 IPv4 环回：否则 dev 服务器只监听 ::1，127.0.0.1 打不开
    port: 5176,
    strictPort: true, // 端口被占就直接报错，别偷偷换一个 —— 四个版本要能对号入座
    proxy: {
      "/api": { target: "http://127.0.0.1:8003", changeOrigin: true },
    },
  },
  build: { outDir: "dist" },
});
