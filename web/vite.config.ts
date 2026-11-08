import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      injectRegister: "auto",
      includeAssets: ["favicon.svg", "apple-touch-icon.png"],
      manifest: {
        name: "와인일기",
        short_name: "와인일기",
        description: "마신 와인을 사진, 별점, 음성으로 기록하는 개인 와인일기",
        lang: "ko",
        start_url: "/",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        background_color: "#faf7f5",
        theme_color: "#7a1f2b",
        icons: [
          { src: "icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        navigateFallback: "/index.html",
        // 사진을 눌러 열 때도 앱 화면 대신 사진이 열리도록
        navigateFallbackDenylist: [/^\/api\//, /^\/media\//],
        globPatterns: ["**/*.{js,css,html,png,svg,webmanifest}"],
        runtimeCaching: [
          {
            // 사진·썸네일은 이름(UUID)이 바뀌지 않으므로 한 번 받으면 폰에 두고 쓴다 (오프라인에서도 보임)
            urlPattern: ({ url, sameOrigin }) => sameOrigin && url.pathname.startsWith("/media/"),
            handler: "CacheFirst",
            options: {
              cacheName: "media",
              expiration: { maxEntries: 400, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [200] },
            },
          },
        ],
      },
    }),
  ],
  server: {
    // 개발 중에는 PC에서 띄운 FastAPI(127.0.0.1:8000)로 API 요청을 넘긴다
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
