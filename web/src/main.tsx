import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { startSync } from "./lib/sync";
import "./styles.css";

// 앱을 열면 폰에 쌓인 변경을 바로 보낸다 (돌아올 때, 연결될 때도)
startSync();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
