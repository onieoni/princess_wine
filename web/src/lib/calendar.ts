// 달력 보기와 평점 변화 그래프의 계산 (화면과 떼어 놓아 테스트한다)

/** 이 폰 시간대의 날짜 열쇠 "YYYY-MM-DD" */
export function dayKey(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export type Month = { year: number; month: number }; // month: 0~11

export function addMonths(m: Month, delta: number): Month {
  const d = new Date(m.year, m.month + delta, 1);
  return { year: d.getFullYear(), month: d.getMonth() };
}

/** 한 달 격자: 일요일부터 시작하는 주 단위, 그 달이 아닌 칸은 null */
export function monthGrid(m: Month): (Date | null)[][] {
  const first = new Date(m.year, m.month, 1);
  const days = new Date(m.year, m.month + 1, 0).getDate();
  const cells: (Date | null)[] = Array.from({ length: first.getDay() }, () => null);
  for (let d = 1; d <= days; d++) cells.push(new Date(m.year, m.month, d));
  while (cells.length % 7) cells.push(null);
  const weeks: (Date | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}

/** 그 달의 첫날과 마지막 날 ("YYYY-MM-DD", 검색 필터 from/to 형식) */
export function monthRange(m: Month): { from: string; to: string } {
  return { from: dayKey(new Date(m.year, m.month, 1)), to: dayKey(new Date(m.year, m.month + 1, 0)) };
}

/** 마신 날(이 폰 시간대)별로 묶는다 */
export function groupByDay<T extends { tasted_at: string }>(items: T[]): Map<string, T[]> {
  const map = new Map<string, T[]>();
  for (const t of items) {
    const key = dayKey(new Date(t.tasted_at));
    const list = map.get(key);
    if (list) list.push(t);
    else map.set(key, [t]);
  }
  return map;
}

// --- 평점 변화 그래프 ---
export type RatingPoint = { id: string; time: number; rating: number; x: number; y: number };

export const RATING_MIN = 0.5;
export const RATING_MAX = 5;

/**
 * 별점이 있는 기록을 날짜 순으로 놓고 그래프 좌표를 계산한다.
 * x: 시간 비례 (모두 같은 날이면 가운데), y: 0.5~5점을 위아래 여백 안에 놓는다.
 */
export function ratingPoints(
  items: { id: string; tasted_at: string; rating: number | null }[],
  box: { left: number; right: number; top: number; bottom: number },
): RatingPoint[] {
  const rated = items
    .filter((t): t is { id: string; tasted_at: string; rating: number } => t.rating !== null)
    .map((t) => ({ id: t.id, time: Date.parse(t.tasted_at), rating: t.rating }))
    .sort((a, b) => a.time - b.time);
  if (rated.length === 0) return [];
  const t0 = rated[0].time;
  const t1 = rated[rated.length - 1].time;
  const width = box.right - box.left;
  const height = box.bottom - box.top;
  return rated.map((p) => ({
    ...p,
    x: t1 === t0 ? box.left + width / 2 : box.left + ((p.time - t0) / (t1 - t0)) * width,
    y: box.bottom - ((p.rating - RATING_MIN) / (RATING_MAX - RATING_MIN)) * height,
  }));
}

/** 가로 위치에서 가장 가까운 점 (손가락·마우스가 선을 정확히 짚지 않아도 되게) */
export function nearestPoint(points: RatingPoint[], x: number): RatingPoint | null {
  let best: RatingPoint | null = null;
  for (const p of points) if (!best || Math.abs(p.x - x) < Math.abs(best.x - x)) best = p;
  return best;
}
