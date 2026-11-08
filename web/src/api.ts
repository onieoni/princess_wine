// 맥미니 서버 API. 응답 형식은 server/app/schemas.py 와 맞춘다.

export type Repurchase = "yes" | "maybe" | "no";
export type PriceBand = "under_10k" | "10k_30k" | "30k_50k" | "50k_100k" | "over_100k";
export type WineType = "red" | "white" | "rose" | "sparkling" | "dessert" | "fortified";
export type TasteField = "sweetness" | "acidity" | "tannin" | "body" | "finish";

export type Health = {
  status: string;
  version: string;
  time: string;
  data_dir_writable: boolean;
  ffmpeg: boolean;
  web_built: boolean;
  ai_provider?: string;
  ai_model?: string | null;
  transcriber?: string;
  transcriber_model?: string | null;
  ai_problems?: string[];
  job_handlers?: string[];
  jobs?: Record<string, number>;
  /** 마지막 백업 결과 (ops/backup.sh). 한 번도 안 했으면 null */
  backup?: {
    ok: boolean;
    at: string | null;
    last_ok_at: string | null;
    message: string | null;
    snapshots: number;
    location: string | null;
  } | null;
};

export type WineBrief = {
  id: string;
  name: string | null;
  producer: string | null;
  vintage: number | null;
  type: WineType | null;
};

export type Job = {
  id: number;
  kind: "label" | "transcribe" | "structure";
  target_id: string;
  status: "queued" | "running" | "done" | "failed";
  attempts: number;
  last_error: string | null;
};

export type Photo = {
  id: string;
  tasting_id: string | null;
  cellar_item_id?: string | null; // 셀러에 넣은 병 사진 (M11)
  kind: "label" | "bottle" | "other";
  url: string;
  thumb_url: string;
  width: number;
  height: number;
  bytes: number;
  created_at: string;
};

export type TastingSummary = {
  id: string;
  status: "draft" | "complete";
  tasted_at: string;
  rating: number | null;
  repurchase: Repurchase | null;
  price_band: PriceBand | null;
  summary: string | null;
  wine: WineBrief | null;
  thumb_url: string | null;
  pending_jobs: number;
};

/** 와인 상세의 시음 기록: 요약 + 맛 프로필 */
export type WineTasting = TastingSummary &
  Record<TasteField, number | null> & {
    aromas: string[];
    food_pairing: string | null;
  };

/** 내 와인 목록 한 줄: 와인 요약 + 내 기록 통계 */
export type WineListItem = WineBrief & {
  country: string | null;
  region: string | null;
  cover_thumb_url: string | null;
  count: number;
  avg_rating: number | null;
  last_rating: number | null;
  last_tasted_at: string | null;
};

/** 기록 화면의 '전에 마신 와인이에요' */
export type WineHistory = {
  others_count: number;
  previous_count: number;
  last: { id: string; tasted_at: string; rating: number | null } | null;
  avg_rating: number | null;
  other_vintages: WineListItem[];
};

export type WineCandidate = { wine: WineListItem; reason: "same" | "other_vintage" | "similar"; score: number };

export type LookupMatch = WineListItem & {
  tastings: {
    id: string;
    status: "draft" | "complete";
    tasted_at: string;
    rating: number | null;
    summary: string | null;
    price_band: PriceBand | null;
    repurchase: Repurchase | null;
  }[];
  cellar_quantity?: number; // 셀러에 남은 병 수 (0.11 서버부터)
};

export type LookupResult = {
  label: {
    name: string | null;
    producer: string | null;
    vintage: number | null;
    country: string | null;
    region: string | null;
    grapes: string[];
    type: WineType | null;
  } | null;
  exact: LookupMatch | null;
  other_vintages: LookupMatch[];
  similar: LookupMatch[];
};

export type TastingDetail = WineTasting & {
  /** 셀러에서 '마시기'로 시작한 기록 (M11) */
  cellar_item_id?: string | null;
  /** 0.8 서버부터. 폰에 저장된 예전 기록에는 없을 수 있음 */
  wine_history?: WineHistory | null;
  note: string | null;
  transcript: string | null;
  user_edited: string[];
  photos: Photo[];
  jobs: Job[];
  created_at: string;
  updated_at: string;
};

export type TastingPage = { items: TastingSummary[]; next_cursor: string | null };

/** 검색 결과 한 쪽 (M9) */
export type SearchPage = { items: TastingSummary[]; total: number; next_offset: number | null };

/** 필터에 보여 줄 값과 기록 수, 표기 묶음표 */
export type Facet = { key: string; label: string; count: number };
export type Facets = { types: Facet[]; countries: Facet[]; grapes: Facet[]; aliases: [string, string][] };

export type Wine = {
  id: string;
  name: string | null;
  producer: string | null;
  vintage: number | null;
  country: string | null;
  region: string | null;
  grapes: string[];
  type: WineType | null;
  abv: number | null;
  cover_thumb_url: string | null;
  cover_url?: string | null; // 0.6 서버부터 (폰에 저장된 예전 값에는 없을 수 있음)
  cellar_quantity?: number; // 셀러에 남은 병 수 (0.11 서버부터)
  tastings: WineTasting[];
  created_at: string;
  updated_at: string;
};

export type TastingPatch = Partial<
  Record<TasteField, number | null> & {
    wine_id: string | null;
    status: "draft" | "complete";
    tasted_at: string;
    rating: number | null;
    repurchase: Repurchase | null;
    price_band: PriceBand | null;
    aromas: string[];
    food_pairing: string | null;
    summary: string | null;
    note: string | null;
    cellar_item_id: string | null;
  }
>;

/** 병당 가격(원) → 가격대 (셀러에서 마시기) */
export function priceBandOf(krw: number | null | undefined): PriceBand | null {
  if (krw === null || krw === undefined) return null;
  if (krw < 10_000) return "under_10k";
  if (krw < 30_000) return "10k_30k";
  if (krw < 50_000) return "30k_50k";
  if (krw < 100_000) return "50k_100k";
  return "over_100k";
}

/** 셀러 항목 (M11) */
export type CellarSource = "manual" | "photo" | "import";
export type CellarItem = {
  id: string;
  wine: WineBrief | null;
  quantity: number;
  price_krw: number | null; // 병당 가격(원)
  shop: string | null;
  purchased_on: string | null; // YYYY-MM-DD
  memo: string | null;
  source: CellarSource;
  thumb_url: string | null;
  pending_jobs: number;
  created_at: string;
  updated_at: string;
};
export type CellarDetail = CellarItem & {
  photos: Photo[];
  jobs: Job[];
  wine_stats: WineListItem | null;
  drunk: TastingSummary[];
};
export type CellarPatch = Partial<{
  wine_id: string | null;
  quantity: number;
  price_krw: number | null;
  shop: string | null;
  purchased_on: string | null;
  memo: string | null;
  source: CellarSource;
  import_key: string | null; // 주문내역에서 가져온 항목 (M12)
}>;

/** 주문내역 미리보기 (M12). 서버는 아무것도 저장하지 않는다 */
export type ImportItem = {
  name: string;
  producer: string | null;
  vintage: number | null;
  quantity: number;
  price_krw: number | null;
  is_wine: boolean;
  type: WineType | null;
  country: string | null;
  import_key: string;
  already_imported: boolean;
  match: { wine: WineListItem; reason: "exact" | "similar" } | null;
};
export type ImportPreview = { shop: string | null; ordered_on: string | null; redacted: number; items: ImportItem[] };

export type WinePatch = Partial<{
  name: string | null;
  producer: string | null;
  vintage: number | null;
  country: string | null;
  region: string | null;
  grapes: string[];
  type: WineType | null;
  abv: number | null;
}>;

export type AiUsage = {
  days: number;
  items: {
    kind: string;
    provider: string;
    model: string;
    calls: number;
    failed: number;
    input_tokens: number;
    output_tokens: number;
    avg_seconds: number;
    est_usd: number | null;
  }[];
  total_est_usd: number | null;
};

/** 통계 (3단계 M13) */
export type StatsPeriod = "all" | "year" | "3m";
export type StatGroup = { key: string; label: string; count: number; avg_rating: number | null };
export type StatMonth = { month: string; count: number; avg_rating: number | null };
export type StatBand = { band: PriceBand; count: number; avg_rating: number | null };
export type ValueWine = {
  wine: WineBrief;
  count: number;
  avg_rating: number;
  price_krw: number | null;
  price_band: PriceBand | null;
  price_source: "cellar" | "band" | null;
};
export type Stats = {
  period: StatsPeriod;
  since: string | null;
  generated_at: string;
  tastings: number;
  no_wine: number;
  rated: number;
  avg_rating: number | null;
  wines: number;
  repurchase_yes: number;
  repurchase_answered: number;
  months: StatMonth[];
  types: StatGroup[];
  countries: StatGroup[];
  grapes: StatGroup[];
  taste: Record<TasteField, number | null> & { count: number };
  price_bands: StatBand[];
  price_unknown: number;
  value: ValueWine[];
};

/** 취향 분석 (3단계 M14) */
export type Recommendation = { title: string; why: string; examples: string[]; price_hint: string | null };
export type Insight = {
  id: string;
  generated_at: string;
  based_on_count: number;
  model: string;
  content: { summary: string; likes: string[]; dislikes: string[]; recommendations: Recommendation[]; note: string | null };
};
export type InsightsPage = { items: Insight[]; tastings: number; rated: number; min_rated: number; new_since: number };

/** 내보내기 (3단계 M15) */
export type ExportInfo = { tastings: number; wines: number; cellar: number; photos: number; photo_bytes: number };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

function detailMessage(data: unknown): string | null {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: unknown };
    if (typeof first?.msg === "string") return `입력값 오류: ${first.msg}`;
  }
  return null;
}

// 서버에 닿았는지 알려 준다 (동기화가 연결 상태를 알고, 연결되면 바로 보내도록)
type ReachabilityListener = (reachable: boolean) => void;
let reachabilityListener: ReachabilityListener | null = null;
export function setReachabilityListener(listener: ReachabilityListener | null) {
  reachabilityListener = listener;
}

// Tailscale은 맥미니의 서버가 꺼져 있으면 502를 돌려준다
const GATEWAY_ERRORS = new Set([502, 503, 504]);

/** 연결 문제나 서버 일시 오류라서 나중에 다시 보내면 되는 오류인지 */
export function isTransientError(err: unknown): boolean {
  if (!(err instanceof ApiError)) return true; // 알 수 없는 오류는 잃지 않도록 다시 시도
  return err.status === 0 || err.status >= 500 || err.status === 408 || err.status === 429;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { cache: "no-store", ...init });
  } catch {
    reachabilityListener?.(false);
    throw new ApiError("맥미니에 연결할 수 없어요. Tailscale이 켜져 있는지 확인해 주세요.", 0);
  }
  reachabilityListener?.(!GATEWAY_ERRORS.has(res.status));
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(detailMessage(data) ?? `서버 오류 (HTTP ${res.status})`, res.status);
  return data as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getHealth = () => request<Health>("/api/health");
export const getAiUsage = (days = 30) => request<AiUsage>(`/api/ai-usage?days=${days}`);

export function listTastings(params: { status?: "draft" | "complete"; cursor?: string | null; limit?: number }) {
  const q = new URLSearchParams();
  if (params.status) q.set("status", params.status);
  if (params.cursor) q.set("cursor", params.cursor);
  q.set("limit", String(params.limit ?? 20));
  return request<TastingPage>(`/api/tastings?${q}`);
}

export const getTasting = (id: string) => request<TastingDetail>(`/api/tastings/${id}`);
export const putTasting = (id: string, patch: TastingPatch) => request<TastingDetail>(`/api/tastings/${id}`, json("PUT", patch));
export const deleteTasting = (id: string) => request<void>(`/api/tastings/${id}`, { method: "DELETE" });
export const restructure = (id: string) => request<TastingDetail>(`/api/tastings/${id}/structure`, { method: "POST" });
export const retryJobs = (id: string) => request<TastingDetail>(`/api/tastings/${id}/retry`, { method: "POST" });

/** 사진 올리기: 기록의 사진(tastingId) 또는 셀러에 넣을 병 사진(cellarItemId) */
export function uploadPhoto(
  photoId: string,
  owner: { tastingId?: string | null; cellarItemId?: string | null },
  blob: Blob,
  kind: Photo["kind"] = "label",
) {
  const form = new FormData();
  if (owner.tastingId) form.append("tasting_id", owner.tastingId);
  if (owner.cellarItemId) form.append("cellar_item_id", owner.cellarItemId);
  form.append("kind", kind);
  form.append("file", blob, "photo.jpg");
  return request<Photo>(`/api/photos/${photoId}`, { method: "PUT", body: form });
}

export const getWine = (id: string) => request<Wine>(`/api/wines/${id}`);
export const putWine = (id: string, patch: WinePatch) => request<Wine>(`/api/wines/${id}`, json("PUT", patch));
export const patchWine = (id: string, patch: WinePatch) => request<Wine>(`/api/wines/${id}`, json("PATCH", patch));

// --- 재시음 매칭·매장에서 찾아보기 (M8) ---
export const listWines = () => request<WineListItem[]>("/api/wines");

// --- 셀러 (M11) ---
export const listCellar = () => request<CellarItem[]>("/api/cellar");
export const getCellarItem = (id: string) => request<CellarDetail>(`/api/cellar/${id}`);
export const putCellarItem = (id: string, patch: CellarPatch) => request<CellarDetail>(`/api/cellar/${id}`, json("PUT", patch));
export const deleteCellarItem = (id: string) => request<void>(`/api/cellar/${id}`, { method: "DELETE" });
export const parseOrderText = (text: string) => request<ImportPreview>("/api/cellar/import/parse", json("POST", { text }));

// --- 검색 (M9) ---
export const searchTastings = (params: URLSearchParams) => request<SearchPage>(`/api/search?${params}`);
export const getFacets = () => request<Facets>("/api/facets");
export const similarWines = (id: string) => request<WineCandidate[]>(`/api/wines/${id}/similar`);
export const getExportInfo = () => request<ExportInfo>("/api/export/info");
export const exportUrl = (photos: boolean) => `/api/export.zip?photos=${photos}&tz_offset=${-new Date().getTimezoneOffset()}`;
export const getInsights = () => request<InsightsPage>("/api/insights");
export const runInsight = () => request<Insight>("/api/insights", { method: "POST" });
// 폰의 시간대(UTC보다 몇 분 빠른지)로 월별·기간을 나눈다
export const getStats = (period: StatsPeriod) =>
  request<Stats>(`/api/stats?period=${period}&tz_offset=${-new Date().getTimezoneOffset()}`);

/** 매장에서 찾아보기: 사진으로 라벨을 읽고 내 기록과 맞춰 본다. 서버는 아무것도 저장하지 않는다. */
export function lookupPhoto(blob: Blob) {
  const form = new FormData();
  form.append("file", blob, "lookup.jpg");
  return request<LookupResult>("/api/lookup", { method: "POST", body: form });
}

// --- 공통 ---
export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export const newId = () => crypto.randomUUID();

export const WINE_TYPE_LABELS: Record<WineType, string> = {
  red: "레드",
  white: "화이트",
  rose: "로제",
  sparkling: "스파클링",
  dessert: "디저트",
  fortified: "주정강화",
};

export const REPURCHASE_LABELS: Record<Repurchase, string> = {
  yes: "또 살래요",
  maybe: "글쎄요",
  no: "안 살래요",
};

// 화면에 보여 줄 순서대로 (싼 것부터)
export const PRICE_BAND_LABELS: Record<PriceBand, string> = {
  under_10k: "1만원 미만",
  "10k_30k": "1~2만원대",
  "30k_50k": "3~4만원대",
  "50k_100k": "5~9만원대",
  over_100k: "10만원 이상",
};

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("ko-KR", { year: "numeric", month: "long", day: "numeric" });
}

/** "8월 12일" (올해가 아니면 "2025년 8월 12일") */
export function formatShortDate(iso: string): string {
  const d = new Date(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("ko-KR", sameYear ? { month: "long", day: "numeric" } : { year: "numeric", month: "long", day: "numeric" });
}

/** 와인 통계 한 줄: "3번 마셨어요 · 평균 4.2 · 지난번 4.5점 (8월 12일)" */
export function wineStatsText(w: Pick<WineListItem, "count" | "avg_rating" | "last_rating" | "last_tasted_at">): string {
  if (w.count === 0) return "아직 기록이 없어요";
  const parts = [`${w.count}번 마셨어요`];
  if (w.avg_rating !== null && w.count > 1) parts.push(`평균 ${w.avg_rating.toFixed(1)}`);
  if (w.last_tasted_at) {
    parts.push(`지난번 ${w.last_rating !== null ? `${w.last_rating.toFixed(1)}점` : "별점 없음"} (${formatShortDate(w.last_tasted_at)})`);
  }
  return parts.join(" · ");
}

export function wineTitle(wine: WineBrief | null): string {
  return wine?.name || wine?.producer || "와인 정보 없음";
}

export function wineSubtitle(wine: WineBrief | null): string {
  if (!wine) return "";
  return [wine.producer !== wine.name ? wine.producer : null, wine.vintage ?? (wine.name ? "NV" : null)]
    .filter(Boolean)
    .join(" · ");
}

export function latestJob(jobs: Job[], kind: Job["kind"]): Job | undefined {
  return [...jobs].reverse().find((j) => j.kind === kind);
}

export const isPending = (job?: Job) => job?.status === "queued" || job?.status === "running";
