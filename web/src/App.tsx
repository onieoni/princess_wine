import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import Home from "./pages/Home";
import StatusPage from "./pages/StatusPage";
import TastingPage from "./pages/TastingPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/t/:id" element={<TastingPage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
