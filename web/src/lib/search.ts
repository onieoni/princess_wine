// 기록 검색 (M9). 연결되면 서버(/api/search)가 찾고, 연결이 없으면 폰 저장소에서 같은 규칙으로 찾는다.
// 규칙: server/app/services/search.py (띄어쓰기·대소문자·악센트 무시, 표기 묶음, 낱말 모두 포함)
import {
  getFacets,
  searchTastings,
  type Facets,
  type PriceBand,
  type Repurchase,
  type SearchPage,
  type TastingSummary,
  type Wine,
  type WineBrief,
  type WineType,
} from "../api";
import { db, getMeta, setMeta, type LocalTasting } from "./db";
import { compact } from "./wineIndex";

export type SearchSort = "latest" | "rating";

export type SearchFilters = {
  q: string;
  types: WineType[];
  countries: string[]; // 표기를 묶은 기준 글자 (facet key)
  grapes: string[];
  ratingMin: number | null;
  repurchase: Repurchase[];
  priceBands: PriceBand[];
  from: string | null; // YYYY-MM-DD (그날부터)
  to: string | null; // YYYY-MM-DD (그날까지)
  sort: SearchSort;
};

export const EMPTY_FILTERS: SearchFilters = {
  q: "",
  types: [],
  countries: [],
  grapes: [],
  ratingMin: null,
  repurchase: [],
  priceBands: [],
  from: null,
  to: null,
  sort: "latest",
};

const TYPE_LABELS: Record<string, string> = {
  red: "레드",
  white: "화이트",
  rose: "로제",
  sparkling: "스파클링",
  dessert: "디저트",
  fortified: "주정강화",
};

/** 표기 묶음표로 기준 글자를 만드는 함수 */
export function makeCanon(aliases: [string, string][]): (text: string | null | undefined) => string {
  const sorted = [...aliases].sort((a, b) => b[0].length - a[0].length);
  return (text) => {
    let value = compact(text);
    for (const [from, to] of sorted) value = value.split(from).join(to);
    return value;
  };
}

/** 날짜(YYYY-MM-DD, 이 폰의 시간대)의 0시 */
export function startOfDay(date: string): Date {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function endExclusive(date: string): Date {
  const start = startOfDay(date);
  return new Date(start.getFullYear(), start.getMonth(), start.getDate() + 1);
}

/** 서버 검색: 필터를 쿼리로 바꿔 한 쪽을 받는다. */
export function searchServer(f: SearchFilters, offset: number, limit = 20): Promise<SearchPage> {
  const q = new URLSearchParams();
  if (f.q.trim()) q.set("q", f.q.trim());
  for (const t of f.types) q.append("type", t);
  for (const c of f.countries) q.append("country", c);
  for (const g of f.grapes) q.append("grape", g);
  if (f.ratingMin !== null) q.set("rating_min", String(f.ratingMin));
  for (const r of f.repurchase) q.append("repurchase", r);
  for (const p of f.priceBands) q.append("price_band", p);
  if (f.from) q.set("from", startOfDay(f.from).toISOString());
  if (f.to) q.set("to", endExclusive(f.to).toISOString());
  q.set("sort", f.sort);
  q.set("offset", String(offset));
  q.set("limit", String(limit));
  return searchTastings(q);
}

// --- 필터 목록 (폰에 저장해 오프라인에서도 보여 준다) ---
const FACETS_KEY = "facets";

export async function cachedFacets(): Promise<Facets | null> {
  return (await getMeta<Facets>(FACETS_KEY)) ?? null;
}

export async function refreshFacets(): Promise<Facets> {
  const facets = await getFacets();
  await setMeta(FACETS_KEY, facets);
  return facets;
}

// --- 폰에서 찾기 (오프라인) ---
type Searchable = TastingSummary & Partial<Pick<LocalTasting, "note" | "aromas" | "food_pairing" | "transcript">>;

export function localHaystack(t: Searchable, wine: Wine | null, brief: WineBrief | null, canon: (s: string | null | undefined) => string): string {
  const parts: (string | null | undefined)[] = [t.note, t.summary, t.food_pairing, t.transcript, ...(t.aromas ?? [])];
  const w = wine ?? brief;
  if (w) parts.push(w.name, w.producer, TYPE_LABELS[w.type ?? ""]);
  if (wine) parts.push(wine.country, wine.region, ...wine.grapes);
  return parts
    .filter((p): p is string => Boolean(p))
    .flatMap((p) => [compact(p), canon(p)])
    .join("|");
}

export function localMatch(
  t: Searchable,
  wine: Wine | null,
  f: SearchFilters,
  canon: (s: string | null | undefined) => string,
): boolean {
  const type = wine?.type ?? t.wine?.type ?? null;
  if (f.types.length && (!type || !f.types.includes(type))) return false;
  if (f.countries.length && (!wine || !f.countries.includes(canon(wine.country)))) return false;
  if (f.grapes.length && (!wine || !wine.grapes.some((g) => f.grapes.includes(canon(g))))) return false;
  if (f.ratingMin !== null && (t.rating === null || t.rating < f.ratingMin)) return false;
  if (f.repurchase.length && (!t.repurchase || !f.repurchase.includes(t.repurchase))) return false;
  if (f.priceBands.length && (!t.price_band || !f.priceBands.includes(t.price_band))) return false;
  const when = Date.parse(t.tasted_at);
  if (f.from && when < startOfDay(f.from).getTime()) return false;
  if (f.to && when >= endExclusive(f.to).getTime()) return false;
  const words = f.q.split(/\s+/).filter((w) => compact(w));
  if (words.length === 0) return true;
  const hay = localHaystack(t, wine, t.wine, canon);
  return words.every((w) => hay.includes(compact(w)) || hay.includes(canon(w)));
}

export function sortTastings<T extends TastingSummary>(items: T[], sort: SearchSort): T[] {
  const time = (t: T) => Date.parse(t.tasted_at);
  return [...items].sort((a, b) =>
    sort === "rating"
      ? (b.rating !== null ? 1 : 0) - (a.rating !== null ? 1 : 0) || (b.rating ?? 0) - (a.rating ?? 0) || time(b) - time(a)
      : time(b) - time(a),
  );
}

/** 폰 저장소에 있는 기록에서 찾는다 (와인 상세를 받아 둔 기록은 국가·품종까지). */
export async function searchLocal(f: SearchFilters): Promise<LocalTasting[]> {
  const facets = await cachedFacets();
  const canon = makeCanon(facets?.aliases ?? []);
  const [tastings, wines] = await Promise.all([db.tastings.toArray(), db.wines.toArray()]);
  const byId = new Map(wines.map((w) => [w.id, w]));
  const found = tastings.filter((t) => localMatch(t, t.wine ? (byId.get(t.wine.id) ?? null) : null, f, canon));
  return sortTastings(found, f.sort);
}

/** 필터를 몇 개 골랐는지 (검색어·정렬 빼고) */
export function activeFilterCount(f: SearchFilters): number {
  return (
    f.types.length +
    f.countries.length +
    f.grapes.length +
    f.repurchase.length +
    f.priceBands.length +
    (f.ratingMin !== null ? 1 : 0) +
    (f.from || f.to ? 1 : 0)
  );
}

// --- 주소(쿼리)와 필터 사이 변환: 기록을 보고 돌아와도 검색 조건이 그대로 남게 ---
export function filtersFromParams(p: URLSearchParams): SearchFilters {
  const rating = p.get("rating_min");
  return {
    q: p.get("q") ?? "",
    types: p.getAll("type") as WineType[],
    countries: p.getAll("country"),
    grapes: p.getAll("grape"),
    ratingMin: rating ? Number(rating) : null,
    repurchase: p.getAll("repurchase") as Repurchase[],
    priceBands: p.getAll("price_band") as PriceBand[],
    from: p.get("from"),
    to: p.get("to"),
    sort: p.get("sort") === "rating" ? "rating" : "latest",
  };
}

export function filtersToParams(f: SearchFilters): URLSearchParams {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  f.types.forEach((v) => p.append("type", v));
  f.countries.forEach((v) => p.append("country", v));
  f.grapes.forEach((v) => p.append("grape", v));
  if (f.ratingMin !== null) p.set("rating_min", String(f.ratingMin));
  f.repurchase.forEach((v) => p.append("repurchase", v));
  f.priceBands.forEach((v) => p.append("price_band", v));
  if (f.from) p.set("from", f.from);
  if (f.to) p.set("to", f.to);
  if (f.sort !== "latest") p.set("sort", f.sort);
  return p;
}
