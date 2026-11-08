import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import TabLayout from "./components/TabBar";
import CellarItemPage from "./pages/CellarItemPage";
import CellarPage from "./pages/CellarPage";
import ImportPage from "./pages/ImportPage";
import Home from "./pages/Home";
import LookupPage from "./pages/LookupPage";
import SearchPage from "./pages/SearchPage";
import StatsPage from "./pages/StatsPage";
import StatusPage from "./pages/StatusPage";
import TastingPage from "./pages/TastingPage";
import WinePage from "./pages/WinePage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* 아래쪽 탭 막대가 있는 화면 */}
        <Route element={<TabLayout />}>
          <Route path="/" element={<Home />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/cellar" element={<CellarPage />} />
          <Route path="/lookup" element={<LookupPage />} />
          <Route path="/stats" element={<StatsPage />} />
        </Route>
        {/* 기록·와인·상태 화면은 '‹ 뒤로'로 돌아간다 */}
        <Route path="/t/:id" element={<TastingPage />} />
        <Route path="/w/:id" element={<WinePage />} />
        <Route path="/c/:id" element={<CellarItemPage />} />
        <Route path="/cellar/import" element={<ImportPage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
