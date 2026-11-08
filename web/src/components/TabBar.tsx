import { NavLink, Outlet } from "react-router";

const TABS = [
  { to: "/", icon: "🍷", label: "기록", end: true },
  { to: "/search", icon: "🔎", label: "검색" },
  { to: "/cellar", icon: "🍾", label: "셀러" },
  { to: "/lookup", icon: "📷", label: "매장" },
  { to: "/stats", icon: "📊", label: "분석" },
];

/** 아래쪽 탭 막대가 있는 화면 (기록 · 검색 · 셀러 · 매장에서 찾아보기 · 분석). 상태는 분석 화면의 ⚙︎에서. */
export default function TabLayout() {
  return (
    <div className="with-tabs">
      <Outlet />
      <nav className="tabbar" aria-label="화면 바꾸기">
        {TABS.map((t) => (
          <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => (isActive ? "active" : undefined)}>
            <span className="tab-icon" aria-hidden="true">
              {t.icon}
            </span>
            {t.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
