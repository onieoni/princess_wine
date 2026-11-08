// 서버에서 받은 값을 폰 저장소에 넣는다. 아직 못 보낸 수정은 그 위에 다시 덧씌운다.
import {
  ApiError,
  getCellarItem,
  getTasting,
  getWine,
  listCellar,
  listTastings,
  type CellarDetail,
  type CellarPatch,
  type TastingDetail,
  type TastingPatch,
  type TastingSummary,
  type Wine,
  type WineBrief,
} from "../api";
import { db, type LocalCellarItem, type LocalTasting, type OutboxEntry } from "./db";

export const LIST_PAGE = 20;
const DRAFT_LIMIT = 50;

// 서버가 '사용자가 직접 고친 항목'으로 기록하는 것 (server/app/api/tastings.py USER_TRACKED_FIELDS)
const USER_TRACKED = new Set([
  "sweetness",
  "acidity",
  "tannin",
  "body",
  "finish",
  "aromas",
  "food_pairing",
  "summary",
  "rating",
  "repurchase",
  "price_band",
]);

const SUMMARY_KEYS = [
  "status",
  "tasted_at",
  "rating",
  "repurchase",
  "price_band",
  "summary",
  "wine",
  "thumb_url",
  "pending_jobs",
] as const;

export function emptyTasting(id: string, tastedAt: string): LocalTasting {
  const now = new Date().toISOString();
  return {
    id,
    status: "draft",
    tasted_at: tastedAt,
    rating: null,
    repurchase: null,
    price_band: null,
    summary: null,
    wine: null,
    thumb_url: null,
    pending_jobs: 0,
    sweetness: null,
    acidity: null,
    tannin: null,
    body: null,
    finish: null,
    aromas: [],
    food_pairing: null,
    note: null,
    transcript: null,
    user_edited: [],
    photos: [],
    jobs: [],
    wine_history: null,
    created_at: now,
    updated_at: now,
    synced: false,
    full: true,
  };
}

export function toBrief(wine: Wine): WineBrief {
  return { id: wine.id, name: wine.name, producer: wine.producer, vintage: wine.vintage, type: wine.type };
}

/** 와인 ID로 기록에 보여 줄 와인 요약을 만든다 (폰에 없으면 ID만). */
export async function briefFor(wineId: string | null | undefined): Promise<WineBrief | null> {
  if (!wineId) return null;
  const wine = await db.wines.get(wineId);
  return wine ? toBrief(wine) : { id: wineId, name: null, producer: null, vintage: null, type: null };
}

/** 수정 하나를 기록에 적용한다. wine_id가 있으면 wine(요약)을 바꾼다. */
export function applyPatch(rec: LocalTasting, patch: TastingPatch, wine?: WineBrief | null): LocalTasting {
  const next: LocalTasting = { ...rec };
  const edited = new Set(rec.user_edited);
  for (const [key, value] of Object.entries(patch)) {
    if (key === "wine_id") {
      if (wine !== undefined) next.wine = wine;
      if (rec.wine?.id !== (value as string | null)) next.wine_history = null; // 다른 와인이면 서버가 다시 알려 줌
      continue;
    }
    (next as Record<string, unknown>)[key] = value;
    if (USER_TRACKED.has(key)) edited.add(key);
  }
  next.user_edited = [...edited];
  return next;
}

const isLive = (e: OutboxEntry) => !e.failed;

/** 아직 못 보낸 수정을 순서대로 덧씌운다. */
export async function overlay(rec: LocalTasting): Promise<LocalTasting> {
  const entries = (await db.outbox.where("tastingId").equals(rec.id).sortBy("seq")).filter(isLive);
  let out = rec;
  for (const e of entries) {
    if (e.op !== "tasting") continue;
    const wine = "wine_id" in e.patch ? await briefFor(e.patch.wine_id) : undefined;
    out = applyPatch(out, e.patch, wine);
  }
  // 와인을 고친 것이 아직 안 올라갔으면 폰의 와인 정보로 보여 준다
  if (out.wine) {
    const wineId = out.wine.id;
    const wineChanged = await db.outbox
      .filter((e) => isLive(e) && (e.op === "wine-put" || e.op === "wine-patch") && e.id === wineId)
      .count();
    if (wineChanged) out = { ...out, wine: await briefFor(wineId) };
  }
  return out;
}

// 이번에 지운 기록. 삭제 전에 출발한 목록·상세 응답이 늦게 도착해도 되살리지 않는다.
const deletedIds = new Set<string>();

export function rememberDeleted(id: string): void {
  deletedIds.add(id);
}

/** 테스트용 */
export function forgetDeletedForTests(): void {
  deletedIds.clear();
}

async function hasPendingDelete(id: string): Promise<boolean> {
  if (deletedIds.has(id)) return true;
  const n = await db.outbox
    .where("tastingId")
    .equals(id)
    .filter((e) => e.op === "delete")
    .count();
  return n > 0;
}

export async function mergeServerDetail(detail: TastingDetail): Promise<void> {
  await db.transaction("rw", [db.tastings, db.outbox, db.wines], async () => {
    if (await hasPendingDelete(detail.id)) return;
    await db.tastings.put(await overlay({ ...detail, synced: true, full: true }));
  });
}

export async function mergeSummaries(items: TastingSummary[]): Promise<void> {
  await db.transaction("rw", [db.tastings, db.outbox, db.wines], async () => {
    for (const s of items) {
      if (await hasPendingDelete(s.id)) continue;
      const existing = await db.tastings.get(s.id);
      let base: LocalTasting;
      if (existing?.full) {
        base = { ...existing, synced: true };
        for (const key of SUMMARY_KEYS) (base as Record<string, unknown>)[key] = s[key];
      } else {
        base = { ...emptyTasting(s.id, s.tasted_at), ...s, synced: true, full: false };
      }
      await db.tastings.put(await overlay(base));
    }
  });
}

/** 기록 하나를 서버에서 다시 받는다. 서버에서 지워졌으면 'gone'. */
export async function refreshTasting(id: string): Promise<"ok" | "gone"> {
  // 폰에서 막 만든 기록은 아직 서버에 없다 (올라가면 그 응답으로 맞춰진다)
  const local = await db.tastings.get(id);
  if (local && !local.synced) {
    const waiting = await db.outbox.where("tastingId").equals(id).filter(isLive).count();
    if (waiting > 0) return "ok";
  }
  try {
    await mergeServerDetail(await getTasting(id));
    return "ok";
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
    return db.transaction("rw", [db.tastings, db.outbox], async () => {
      const local = await db.tastings.get(id);
      if (!local) return "gone" as const;
      const pending = await db.outbox.where("tastingId").equals(id).filter(isLive).count();
      if (local.synced && pending === 0) {
        await db.tastings.delete(id); // 다른 기기에서 지운 기록
        return "gone" as const;
      }
      return "ok" as const; // 아직 서버에 안 올라간 기록
    });
  }
}

const time = (iso: string) => Date.parse(iso);

/** 홈 목록: 작성 중과 완료한 기록 첫 쪽을 받아 폰에 넣고, 서버에서 사라진 기록은 폰에서도 지운다. */
export async function refreshLists(): Promise<{ nextCursor: string | null }> {
  const [drafts, done] = await Promise.all([
    listTastings({ status: "draft", limit: DRAFT_LIMIT }),
    listTastings({ status: "complete", limit: LIST_PAGE }),
  ]);
  const items = [...drafts.items, ...done.items];
  await mergeSummaries(items);

  const seen = new Set(items.map((t) => t.id));
  // 목록이 잘렸으면 마지막 항목보다 최근인 범위만 확인할 수 있다
  const floor = (page: { items: TastingSummary[]; next_cursor: string | null }) =>
    page.next_cursor && page.items.length > 0 ? time(page.items[page.items.length - 1].tasted_at) : -Infinity;
  const floors = { draft: floor(drafts), complete: floor(done) };
  await db.transaction("rw", [db.tastings, db.outbox], async () => {
    const busy = new Set((await db.outbox.filter(isLive).toArray()).map((e) => e.tastingId));
    const stale = await db.tastings
      .filter((t) => t.synced && !seen.has(t.id) && !busy.has(t.id) && time(t.tasted_at) >= floors[t.status])
      .primaryKeys();
    await db.tastings.bulkDelete(stale);
  });
  return { nextCursor: done.next_cursor };
}

export async function loadMoreTastings(cursor: string): Promise<{ nextCursor: string | null }> {
  const page = await listTastings({ status: "complete", cursor, limit: LIST_PAGE });
  await mergeSummaries(page.items);
  return { nextCursor: page.next_cursor };
}

/** 서버 와인 정보를 폰에 넣고, 그 와인을 가리키는 기록의 요약도 바꾼다. */
export async function saveWine(wine: Wine): Promise<void> {
  await db.transaction("rw", [db.wines, db.tastings, db.outbox, db.cellar], async () => {
    await db.wines.put(wine);
    const linked = await db.tastings.filter((t) => t.wine?.id === wine.id).toArray();
    for (const t of linked) await db.tastings.put(await overlay({ ...t, wine: toBrief(wine) }));
    const items = await db.cellar.filter((c) => c.wine?.id === wine.id).toArray();
    for (const c of items) await db.cellar.put({ ...c, wine: toBrief(wine) });
  });
}

/** 와인 정보를 서버에서 받는다. 폰에서 고친 것이 아직 안 올라갔으면 폰 값을 둔다. 서버에도 폰에도 없으면 'gone'. */
export async function refreshWine(id: string): Promise<"ok" | "gone"> {
  const pending = await db.outbox
    .filter((e) => isLive(e) && (e.op === "wine-put" || e.op === "wine-patch") && e.id === id)
    .count();
  if (pending) return "ok";
  try {
    await saveWine(await getWine(id));
    return "ok";
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
    return (await db.wines.get(id)) ? "ok" : "gone";
  }
}

/** 지운 기록인지 (대기열의 삭제 또는 이번에 지운 것) — 와인 상세의 시음 목록에서 뺀다 */
export function isDeletedLocally(id: string): boolean {
  return deletedIds.has(id);
}

/** 폰에서 만든 와인 ID를 서버가 돌려준 ID로 바꾼다 (같은 와인이 이미 서버에 있을 때). */
export async function remapWine(from: string, to: string): Promise<void> {
  await db.transaction("rw", [db.outbox, db.wines, db.tastings, db.cellar], async () => {
    await db.outbox.toCollection().modify((e) => {
      if (e.op === "tasting" && e.patch.wine_id === from) e.patch = { ...e.patch, wine_id: to };
      if (e.op === "cellar-put" && e.patch.wine_id === from) e.patch = { ...e.patch, wine_id: to };
      if ((e.op === "wine-put" || e.op === "wine-patch") && e.id === from) e.id = to;
    });
    await db.wines.delete(from);
    const linked = await db.tastings.filter((t) => t.wine?.id === from).toArray();
    for (const t of linked) await db.tastings.put({ ...t, wine: t.wine && { ...t.wine, id: to } });
    const items = await db.cellar.filter((c) => c.wine?.id === from).toArray();
    for (const c of items) await db.cellar.put({ ...c, wine: c.wine && { ...c.wine, id: to } });
  });
}

// --- 셀러 (M11): 기록과 같은 방식 — 서버 값 위에 아직 못 보낸 수정을 덧씌운다 ---
const deletedCellarIds = new Set<string>();

export function rememberDeletedCellar(id: string): void {
  deletedCellarIds.add(id);
}

export function emptyCellarItem(id: string): LocalCellarItem {
  const now = new Date().toISOString();
  return {
    id,
    wine: null,
    quantity: 1,
    price_krw: null,
    shop: null,
    purchased_on: null,
    memo: null,
    source: "manual",
    thumb_url: null,
    pending_jobs: 0,
    created_at: now,
    updated_at: now,
    photos: [],
    jobs: [],
    wine_stats: null,
    drunk: [],
    synced: false,
    full: true,
  };
}

export function applyCellarPatch(rec: LocalCellarItem, patch: CellarPatch, wine?: WineBrief | null): LocalCellarItem {
  const next: LocalCellarItem = { ...rec, updated_at: new Date().toISOString() };
  for (const [key, value] of Object.entries(patch)) {
    if (key === "wine_id") {
      if (wine !== undefined) next.wine = wine;
      continue;
    }
    (next as Record<string, unknown>)[key] = value;
  }
  return next;
}

async function overlayCellar(rec: LocalCellarItem): Promise<LocalCellarItem> {
  const entries = (await db.outbox.where("cellarItemId").equals(rec.id).sortBy("seq")).filter(isLive);
  let out = rec;
  for (const e of entries) {
    if (e.op !== "cellar-put") continue;
    const wine = "wine_id" in e.patch ? await briefFor(e.patch.wine_id) : undefined;
    out = applyCellarPatch(out, e.patch, wine);
  }
  return out;
}

async function cellarDeletePending(id: string): Promise<boolean> {
  if (deletedCellarIds.has(id)) return true;
  const n = await db.outbox.where("cellarItemId").equals(id).filter((e) => e.op === "cellar-delete").count();
  return n > 0;
}

export async function mergeCellarDetail(detail: CellarDetail): Promise<void> {
  await db.transaction("rw", [db.cellar, db.outbox, db.wines], async () => {
    if (await cellarDeletePending(detail.id)) return;
    await db.cellar.put(await overlayCellar({ ...detail, synced: true, full: true }));
  });
}

/** 셀러 전체를 서버에서 받아 폰에 넣고, 서버에서 사라진 항목은 폰에서도 지운다. */
export async function refreshCellar(): Promise<void> {
  const items = await listCellar();
  await db.transaction("rw", [db.cellar, db.outbox, db.wines], async () => {
    for (const item of items) {
      if (await cellarDeletePending(item.id)) continue;
      const existing = await db.cellar.get(item.id);
      const base: LocalCellarItem = existing?.full
        ? { ...existing, ...item, synced: true }
        : { ...emptyCellarItem(item.id), ...item, synced: true, full: false };
      await db.cellar.put(await overlayCellar(base));
    }
    const seen = new Set(items.map((i) => i.id));
    const busy = new Set((await db.outbox.filter(isLive).toArray()).map((e) => e.cellarItemId));
    const stale = await db.cellar.filter((c) => c.synced && !seen.has(c.id) && !busy.has(c.id)).primaryKeys();
    await db.cellar.bulkDelete(stale);
  });
}

export async function refreshCellarItem(id: string): Promise<"ok" | "gone"> {
  const local = await db.cellar.get(id);
  if (local && !local.synced) {
    const waiting = await db.outbox.where("cellarItemId").equals(id).filter(isLive).count();
    if (waiting > 0) return "ok"; // 폰에서 막 만든 항목
  }
  try {
    await mergeCellarDetail(await getCellarItem(id));
    return "ok";
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
    if (!local) return "gone";
    const pending = await db.outbox.where("cellarItemId").equals(id).filter(isLive).count();
    if (local.synced && pending === 0) {
      await db.cellar.delete(id);
      return "gone";
    }
    return "ok";
  }
}
