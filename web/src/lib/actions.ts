// 화면에서 하는 일. 모두 먼저 폰에 저장하고 대기열에 넣은 뒤 바로 돌아온다 (연결이 없어도 됨).
import {
  newId,
  priceBandOf,
  type CellarPatch,
  type ImportItem,
  type Photo,
  type TastingPatch,
  type Wine,
  type WineListItem,
  type WinePatch,
} from "../api";
import { db, type LocalCellarItem } from "./db";
import {
  applyCellarPatch,
  applyPatch,
  briefFor,
  emptyCellarItem,
  emptyTasting,
  rememberDeleted,
  rememberDeletedCellar,
  toBrief,
} from "./merge";
import { enqueue, inflightSeq, kick } from "./sync";

async function addPhotoTx(tastingId: string, blob: Blob, kind: Photo["kind"]) {
  const id = newId();
  await db.photos.put({ id, tastingId, kind, blob, createdAt: Date.now() });
  await enqueue({ op: "photo", id }, tastingId);
}

/** 새 기록 (사진이 있으면 함께, 와인을 알면 그 와인에 연결). 마신 시각은 폰에서 만든 시각으로 남긴다.
 *  extra: 처음부터 넣을 값 (셀러에서 마시기: 셀러 항목·가격대) */
export async function createTasting(id: string, photo: Blob | null, wineId?: string, extra: TastingPatch = {}): Promise<void> {
  const now = new Date().toISOString();
  await db.transaction("rw", [db.tastings, db.outbox, db.photos, db.wines], async () => {
    const patch: TastingPatch = { tasted_at: now, ...(wineId ? { wine_id: wineId } : {}), ...extra };
    const rec = applyPatch(emptyTasting(id, now), extra, undefined);
    if (wineId) rec.wine = await briefFor(wineId);
    await db.tastings.put(rec);
    await enqueue({ op: "tasting", id, patch }, id);
    if (photo) await addPhotoTx(id, photo, "label");
  });
  kick();
}

export async function saveTasting(id: string, patch: TastingPatch): Promise<void> {
  await db.transaction("rw", [db.tastings, db.outbox, db.wines], async () => {
    const rec = await db.tastings.get(id);
    if (!rec) return;
    const wine = "wine_id" in patch ? await briefFor(patch.wine_id) : undefined;
    await db.tastings.put(applyPatch(rec, patch, wine));
    await enqueue({ op: "tasting", id, patch }, id);
  });
  kick();
}

export async function addPhoto(tastingId: string, blob: Blob, kind: Photo["kind"] = "label"): Promise<void> {
  await db.transaction("rw", [db.photos, db.outbox], () => addPhotoTx(tastingId, blob, kind));
  kick();
}

/** 와인 직접 입력. 서버에 같은 와인이 이미 있으면 올라갈 때 그 와인으로 바뀐다. */
export async function createWine(tastingId: string, patch: WinePatch): Promise<void> {
  const now = new Date().toISOString();
  const wine: Wine = {
    id: newId(),
    name: patch.name ?? null,
    producer: patch.producer ?? null,
    vintage: patch.vintage ?? null,
    country: patch.country ?? null,
    region: patch.region ?? null,
    grapes: patch.grapes ?? [],
    type: patch.type ?? null,
    abv: patch.abv ?? null,
    cover_thumb_url: null,
    tastings: [],
    created_at: now,
    updated_at: now,
  };
  await db.transaction("rw", [db.wines, db.tastings, db.outbox], async () => {
    await db.wines.put(wine);
    await enqueue({ op: "wine-put", id: wine.id, patch }, tastingId);
    const rec = await db.tastings.get(tastingId);
    if (rec) await db.tastings.put(applyPatch(rec, { wine_id: wine.id }, toBrief(wine)));
    await enqueue({ op: "tasting", id: tastingId, patch: { wine_id: wine.id } }, tastingId);
  });
  kick();
}

export async function editWine(wineId: string, patch: WinePatch): Promise<void> {
  await db.transaction("rw", [db.wines, db.tastings, db.outbox], async () => {
    const wine = await db.wines.get(wineId);
    if (!wine) return;
    const next = { ...wine, ...patch, updated_at: new Date().toISOString() } as Wine;
    await db.wines.put(next);
    const linked = await db.tastings.filter((t) => t.wine?.id === wineId).toArray();
    for (const t of linked) await db.tastings.put({ ...t, wine: toBrief(next) });
    await enqueue({ op: "wine-patch", id: wineId, patch }, null);
  });
  kick();
}

/** 기록 삭제. 서버에 올라간 적이 없으면 폰에서만 지운다. */
export async function deleteTasting(id: string): Promise<void> {
  rememberDeleted(id);
  await db.transaction("rw", [db.tastings, db.outbox, db.photos], async () => {
    const rec = await db.tastings.get(id);
    const entries = await db.outbox.where("tastingId").equals(id).toArray();
    const sending = entries.some((e) => e.seq === inflightSeq());
    const reached = rec?.synced || sending || entries.some((e) => e.tries > 0);
    const removable = entries.filter((e) => e.seq !== inflightSeq() && e.op !== "wine-put" && e.op !== "wine-patch");
    await db.outbox.bulkDelete(removable.map((e) => e.seq!));
    await db.photos.where("tastingId").equals(id).delete();
    await db.tastings.delete(id);
    if (reached) await enqueue({ op: "delete", id }, id);
  });
  kick();
}

/** 목록(내 와인·후보)에서 고른 와인이 폰에 없으면 요약 정보로 넣어 둔다 (오프라인에서도 이름이 보이게).
 *  연결되면 와인 화면이 서버 값으로 바꾼다. */
export async function ensureWineCached(item: WineListItem): Promise<void> {
  await db.transaction("rw", db.wines, async () => {
    if (await db.wines.get(item.id)) return;
    const now = new Date().toISOString();
    await db.wines.put({
      id: item.id,
      name: item.name,
      producer: item.producer,
      vintage: item.vintage,
      country: item.country,
      region: item.region,
      grapes: [],
      type: item.type,
      abv: null,
      cover_thumb_url: item.cover_thumb_url,
      tastings: [],
      created_at: now,
      updated_at: now,
    });
  });
}

export async function requestStructure(id: string): Promise<void> {
  await enqueue({ op: "structure", id }, id);
  kick();
}

export async function requestRetry(id: string): Promise<void> {
  await enqueue({ op: "retry", id }, id);
  kick();
}

// --- 셀러 (M11) ---
async function addCellarPhotoTx(cellarItemId: string, blob: Blob) {
  const id = newId();
  await db.photos.put({ id, tastingId: null, cellarItemId, kind: "label", blob, createdAt: Date.now() });
  await enqueue({ op: "photo", id }, null, cellarItemId);
}

/** 셀러에 넣기. 병 사진이 있으면 함께 올려 라벨 인식으로 와인을 채운다. */
export async function createCellarItem(id: string, patch: CellarPatch, photo: Blob | null = null): Promise<void> {
  await db.transaction("rw", [db.cellar, db.outbox, db.photos, db.wines], async () => {
    const full: CellarPatch = { quantity: 1, source: photo ? "photo" : "manual", ...patch };
    const wine = "wine_id" in full ? await briefFor(full.wine_id) : undefined;
    await db.cellar.put(applyCellarPatch(emptyCellarItem(id), full, wine));
    await enqueue({ op: "cellar-put", id, patch: full }, null, id);
    if (photo) await addCellarPhotoTx(id, photo);
  });
  kick();
}

export async function saveCellarItem(id: string, patch: CellarPatch): Promise<void> {
  await db.transaction("rw", [db.cellar, db.outbox, db.wines], async () => {
    const rec = await db.cellar.get(id);
    if (!rec) return;
    const wine = "wine_id" in patch ? await briefFor(patch.wine_id) : undefined;
    await db.cellar.put(applyCellarPatch(rec, patch, wine));
    await enqueue({ op: "cellar-put", id, patch }, null, id);
  });
  kick();
}

export async function addCellarPhoto(cellarItemId: string, blob: Blob): Promise<void> {
  await db.transaction("rw", [db.photos, db.outbox], () => addCellarPhotoTx(cellarItemId, blob));
  kick();
}

/** 셀러 항목의 와인을 직접 입력 (서버에 같은 와인이 있으면 올라갈 때 그 와인으로 바뀐다). */
export async function createCellarWine(cellarItemId: string, patch: WinePatch): Promise<void> {
  const now = new Date().toISOString();
  const wine: Wine = {
    id: newId(),
    name: patch.name ?? null,
    producer: patch.producer ?? null,
    vintage: patch.vintage ?? null,
    country: patch.country ?? null,
    region: patch.region ?? null,
    grapes: patch.grapes ?? [],
    type: patch.type ?? null,
    abv: patch.abv ?? null,
    cover_thumb_url: null,
    tastings: [],
    created_at: now,
    updated_at: now,
  };
  await db.transaction("rw", [db.wines, db.cellar, db.outbox], async () => {
    await db.wines.put(wine);
    await enqueue({ op: "wine-put", id: wine.id, patch }, null, cellarItemId);
    const rec = await db.cellar.get(cellarItemId);
    if (rec) await db.cellar.put(applyCellarPatch(rec, { wine_id: wine.id }, toBrief(wine)));
    await enqueue({ op: "cellar-put", id: cellarItemId, patch: { wine_id: wine.id } }, null, cellarItemId);
  });
  kick();
}

/** 셀러 항목 삭제. 서버에 올라간 적이 없으면 폰에서만 지운다. 이 항목에서 마신 기록은 남는다. */
export async function deleteCellarItem(id: string): Promise<void> {
  rememberDeletedCellar(id);
  await db.transaction("rw", [db.cellar, db.outbox, db.photos, db.tastings], async () => {
    const rec = await db.cellar.get(id);
    const entries = await db.outbox.where("cellarItemId").equals(id).toArray();
    const sending = entries.some((e) => e.seq === inflightSeq());
    const reached = rec?.synced || sending || entries.some((e) => e.tries > 0);
    const removable = entries.filter((e) => e.seq !== inflightSeq() && e.op !== "wine-put" && e.op !== "wine-patch");
    await db.outbox.bulkDelete(removable.map((e) => e.seq!));
    await db.photos.where("cellarItemId").equals(id).delete();
    await db.cellar.delete(id);
    const drunk = await db.tastings.filter((t) => t.cellar_item_id === id).toArray();
    for (const t of drunk) await db.tastings.put({ ...t, cellar_item_id: null });
    if (reached) await enqueue({ op: "cellar-delete", id }, null, id);
  });
  kick();
}

/** 마시기: 그 와인에 연결된 새 기록(셀러 병당 가격으로 가격대)을 만들고 셀러 수량을 1 줄인다. 새 기록 ID를 돌려준다. */
export async function drinkFromCellar(item: LocalCellarItem): Promise<string> {
  const tastingId = newId();
  const band = priceBandOf(item.price_krw);
  await createTasting(tastingId, null, item.wine?.id, { cellar_item_id: item.id, ...(band ? { price_band: band } : {}) });
  await saveCellarItem(item.id, { quantity: Math.max(0, item.quantity - 1) });
  return tastingId;
}

/** 마시기로 만든 기록을 지울 때 셀러 수량을 1 되돌린다. */
export async function restoreCellarBottle(cellarItemId: string): Promise<void> {
  const rec = await db.cellar.get(cellarItemId);
  if (rec) await saveCellarItem(cellarItemId, { quantity: rec.quantity + 1 });
}

// --- 주문내역 가져오기 (M12) ---
export type ImportRow = ImportItem & { checked: boolean; useMatch: boolean };

/** 미리보기에서 고른 줄을 셀러에 넣는다. 내 와인과 같으면 그 와인에, 아니면 새 와인을 만들어 연결한다 (오프라인이어도 대기열로). */
export async function importToCellar(rows: ImportRow[], shop: string | null, purchasedOn: string | null): Promise<number> {
  let count = 0;
  for (const row of rows) {
    if (!row.checked || !row.name.trim()) continue;
    const id = newId();
    const base: CellarPatch = {
      quantity: Math.max(1, row.quantity),
      price_krw: row.price_krw,
      shop: shop?.trim() || null,
      purchased_on: purchasedOn || null,
      source: "import",
      import_key: row.import_key,
    };
    if (row.useMatch && row.match) {
      await ensureWineCached(row.match.wine);
      await createCellarItem(id, { ...base, wine_id: row.match.wine.id });
    } else {
      await createCellarItem(id, base);
      await createCellarWine(id, {
        name: row.name.trim(),
        producer: row.producer?.trim() || null,
        vintage: row.vintage,
        type: row.type,
        country: row.country,
      });
    }
    count += 1;
  }
  return count;
}
