// 통계 화면 (3단계 M13) 도우미: 가성비 거르기, 막대 그래프 좌표, 마지막 통계 보관(오프라인용).
import { PRICE_BAND_LABELS, type Stats, type StatsPeriod, type TasteField, type ValueWine } from "../api";
import { getMeta, setMeta } from "./db";

export const PERIOD_LABELS: Record<StatsPeriod, string> = { all: "전체", year: "올해", "3m": "최근 3개월" };
export const PERIODS: StatsPeriod[] = ["all", "year", "3m"];
export const VALUE_MIN_RATINGS = [3.5, 4, 4.5];
export const VALUE_LIMIT = 10;

/** 가성비 순위: 기준 별점 이상인 와인 중 가격을 아는 것을 싼 순서로 (서버가 이미 싼 순으로 정렬해 보낸다) */
export function valueRanking(value: ValueWine[], minRating: number, limit = VALUE_LIMIT) {
  const good = value.filter((v) => v.avg_rating >= minRating);
  const priced = good.filter((v) => v.price_source !== null);
  return { items: priced.slice(0, limit), unpriced: good.length - priced.length };
}

export function formatKrw(krw: number): string {
  return `${krw.toLocaleString("ko-KR")}원`;
}

/** 셀러 가격이 있으면 "15,500원", 없으면 기록에 적은 가격대 "1~2만원대" */
export function priceText(v: ValueWine): string {
  if (v.price_krw !== null) return formatKrw(v.price_krw);
  return v.price_band ? PRICE_BAND_LABELS[v.price_band] : "가격 모름";
}

/** "2026-11" → "11월" */
export function monthLabel(month: string): string {
  return `${Number(month.slice(5, 7))}월`;
}

/** "2026-11" → "2026년 11월" */
export function monthLongLabel(month: string): string {
  return `${month.slice(0, 4)}년 ${monthLabel(month)}`;
}

/** 맛 막대는 정수 칸이라 반올림 */
export function roundedTaste(taste: Stats["taste"]): Record<TasteField, number | null> {
  const round = (v: number | null) => (v === null ? null : Math.round(v));
  return {
    sweetness: round(taste.sweetness),
    acidity: round(taste.acidity),
    tannin: round(taste.tannin),
    body: round(taste.body),
    finish: round(taste.finish),
  };
}

/** 세로축 눈금: 0부터 보기 좋은 간격으로 (눈금 4칸 이하) */
export function countTicks(max: number): number[] {
  if (max <= 0) return [0, 1];
  const step = [1, 2, 5, 10, 20, 50, 100, 200, 500].find((s) => Math.ceil(max / s) <= 4) ?? 1000;
  const top = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);
  return ticks;
}

export type Box = { left: number; right: number; top: number; bottom: number };
export type BarGeom = { index: number; x: number; width: number; y: number; height: number; center: number; band: number };

/** 막대 위치. 막대는 24px 이하로 가늘게 두고, 남는 칸은 여백으로 (막대끼리 붙지 않는다) */
export function barLayout(counts: number[], box: Box, top: number): BarGeom[] {
  const band = (box.right - box.left) / Math.max(counts.length, 1);
  const width = Math.max(4, Math.min(24, band * 0.6));
  const plot = box.bottom - box.top;
  return counts.map((count, index) => {
    const height = top > 0 ? (count / top) * plot : 0;
    const center = box.left + band * (index + 0.5);
    return { index, x: center - width / 2, width, y: box.bottom - height, height, center, band };
  });
}

/** 위쪽 끝만 4px 둥글고 바닥은 각진 막대 */
export function barPath(g: Pick<BarGeom, "x" | "y" | "width" | "height">, radius = 4): string {
  if (g.height <= 0) return "";
  const r = Math.min(radius, g.width / 2, g.height);
  const { x, y, width: w, height: h } = g;
  return `M${x},${y + h}V${y + r}A${r},${r} 0 0 1 ${x + r},${y}H${x + w - r}A${r},${r} 0 0 1 ${x + w},${y + r}V${y + h}Z`;
}

/** 통계에서 검색으로: 이 종류·국가·품종·가격대의 기록 (기간이 있으면 그날부터) */
export function searchLink(kind: "type" | "country" | "grape" | "price_band", key: string, since: string | null): string {
  const p = new URLSearchParams();
  p.set(kind, key);
  if (since) p.set("from", since);
  return `/search?${p}`;
}

// --- 마지막으로 받은 통계 (연결이 안 될 때 보여 준다) ---
type Saved = { stats: Stats; savedAt: number };

export async function loadSavedStats(period: StatsPeriod): Promise<Saved | null> {
  return (await getMeta<Saved>(`stats:${period}`)) ?? null;
}

export async function saveStats(stats: Stats): Promise<void> {
  await setMeta(`stats:${stats.period}`, { stats, savedAt: Date.now() } satisfies Saved);
}
