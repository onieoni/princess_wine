import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import Home from "./pages/Home";
import StatusPage from "./pages/StatusPage";
import TastingPage from "./pages/TastingPage";
import WinePage from "./pages/WinePage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/t/:id" element={<TastingPage />} />
        <Route path="/w/:id" element={<WinePage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
