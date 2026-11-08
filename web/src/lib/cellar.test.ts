// 셀러(M11)도 기록과 같은 방식인지: 폰에 먼저 저장 → 대기열로 순서대로 보내기, 마시기, 삭제, 와인 ID 바꾸기
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CellarDetail } from "../api";
import {
  createCellarItem,
  createCellarWine,
  deleteCellarItem,
  drinkFromCellar,
  importToCellar,
  saveCellarItem,
  type ImportRow,
} from "./actions";
import { db } from "./db";
import { emptyCellarItem, forgetDeletedForTests } from "./merge";
import { resetSyncForTests, syncNow, whenIdle } from "./sync";

type Call = { method: string; path: string; body: unknown };
let calls: Call[] = [];
let online = false;
const cellarStore = new Map<string, CellarDetail>();

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function strip(rec: ReturnType<typeof emptyCellarItem>): CellarDetail {
  const { synced: _s, full: _f, ...rest } = rec;
  return rest;
}

beforeEach(async () => {
  resetSyncForTests();
  forgetDeletedForTests();
  calls = [];
  online = false;
  cellarStore.clear();
  await Promise.all(db.tables.map((t) => t.clear()));
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const body = typeof init?.body === "string" ? JSON.parse(init.body) : null;
      const call = { method: init?.method ?? "GET", path: String(input), body };
      calls.push(call);
      if (!online) throw new TypeError("fetch failed");
      const cellar = call.path.match(/^\/api\/cellar\/([^/]+)$/);
      if (cellar && call.method === "PUT") {
        const { wine_id, ...rest } = body as { wine_id?: string };
        const next = { ...(cellarStore.get(cellar[1]) ?? strip(emptyCellarItem(cellar[1]))), ...rest } as CellarDetail;
        if (wine_id !== undefined) next.wine = wine_id ? { id: wine_id, name: "서버 와인", producer: null, vintage: null, type: null } : null;
        cellarStore.set(cellar[1], next);
        return json(next);
      }
      if (cellar && call.method === "GET") return cellarStore.has(cellar[1]) ? json(cellarStore.get(cellar[1])) : json({}, 404);
      if (cellar && call.method === "DELETE") return cellarStore.delete(cellar[1]) ? new Response(null, { status: 204 }) : json({}, 404);
      if (call.path.startsWith("/api/photos/")) return json({ id: "p", kind: "label" }, 201);
      if (call.path.startsWith("/api/wines/") && call.method === "PUT") return json({ id: "server-wine", name: "G7", tastings: [] });
      if (call.path.startsWith("/api/tastings/") && call.method === "PUT") return json({ ...(body as object), id: call.path.split("/").pop() });
      return json({}, 404);
    }),
  );
});

afterEach(async () => {
  await whenIdle();
  resetSyncForTests();
  vi.unstubAllGlobals();
});

describe("셀러", () => {
  it("연결이 없어도 폰에 바로 보이고, 같은 항목의 연속 수정은 하나로 합친다", async () => {
    await createCellarItem("c1", { quantity: 2, price_krw: 25000 }, new Blob(["jpeg"]));
    await whenIdle();
    await saveCellarItem("c1", { shop: "와인앤모어" });
    await whenIdle();
    await saveCellarItem("c1", { quantity: 3 });
    await whenIdle();

    expect(await db.cellar.get("c1")).toMatchObject({ quantity: 3, price_krw: 25000, shop: "와인앤모어", source: "photo", synced: false });
    const queue = await db.outbox.orderBy("seq").toArray();
    expect(queue.map((e) => e.op)).toEqual(["cellar-put", "photo", "cellar-put"]);
    expect(queue[2]).toMatchObject({ cellarItemId: "c1", patch: { shop: "와인앤모어", quantity: 3 } });
    expect((await db.photos.toArray())[0]).toMatchObject({ tastingId: null, cellarItemId: "c1" });
  });

  it("연결되면 순서대로 보내고, 병 사진은 셀러 항목으로 올린다", async () => {
    await createCellarItem("c1", { quantity: 2 }, new Blob(["jpeg"]));
    await whenIdle();
    online = true;
    calls = [];
    await syncNow({ resetBackoff: true });
    await whenIdle();
    expect(calls.map((c) => `${c.method} ${c.path.replace(/[0-9a-f-]{36}/, "ID")}`)).toEqual([
      "PUT /api/cellar/c1",
      "PUT /api/photos/ID",
      "GET /api/cellar/c1",
    ]);
    expect(await db.outbox.count()).toBe(0);
    expect(await db.photos.count()).toBe(0);
    expect((await db.cellar.get("c1"))?.synced).toBe(true);
  });

  it("마시기: 그 와인·셀러 항목에 연결된 기록(가격대 채움)을 만들고 수량을 1 줄인다", async () => {
    await db.cellar.put({ ...emptyCellarItem("c1"), wine: { id: "w", name: "G7", producer: null, vintage: null, type: "red" }, quantity: 2, price_krw: 18000, synced: true });
    const tid = await drinkFromCellar((await db.cellar.get("c1"))!);
    await whenIdle();
    const tasting = await db.tastings.get(tid);
    expect(tasting).toMatchObject({ cellar_item_id: "c1", price_band: "10k_30k", wine: { id: "w" } });
    expect((await db.cellar.get("c1"))?.quantity).toBe(1);
    const queue = await db.outbox.orderBy("seq").toArray();
    expect(queue.map((e) => [e.op, "patch" in e ? e.patch : null])).toEqual([
      ["tasting", expect.objectContaining({ wine_id: "w", cellar_item_id: "c1", price_band: "10k_30k" })],
      ["cellar-put", { quantity: 1 }],
    ]);
  });

  it("직접 입력한 와인이 서버의 와인으로 바뀌면 셀러 항목도 따라 바뀐다", async () => {
    await createCellarItem("c1", {});
    await createCellarWine("c1", { name: "G7" });
    await whenIdle();
    online = true;
    await syncNow({ resetBackoff: true });
    await whenIdle();
    const lastPut = calls.filter((c) => c.path === "/api/cellar/c1" && c.method === "PUT").at(-1);
    expect(lastPut?.body).toEqual({ wine_id: "server-wine" });
    expect((await db.cellar.get("c1"))?.wine?.id).toBe("server-wine");
  });

  it("삭제: 폰의 사진·대기열을 지우고, 이 항목에서 마신 기록은 연결만 끊는다", async () => {
    await createCellarItem("c1", {}, new Blob(["jpeg"]));
    await whenIdle();
    await db.tastings.put({ ...(await import("./merge")).emptyTasting("t1", "2026-11-08T10:00:00Z"), cellar_item_id: "c1" });
    await deleteCellarItem("c1");
    await whenIdle();
    expect(await db.cellar.get("c1")).toBeUndefined();
    expect(await db.photos.count()).toBe(0);
    expect((await db.tastings.get("t1"))?.cellar_item_id).toBeNull();
    // 보내려다 실패한 적이 있어 혹시 몰라 삭제만 남긴다 (서버에 없으면 지운 것으로 봄)
    expect((await db.outbox.toArray()).map((e) => e.op)).toEqual(["cellar-delete"]);
    online = true;
    await syncNow({ resetBackoff: true });
    await whenIdle();
    expect(await db.outbox.count()).toBe(0);
  });
});

describe("주문내역 가져오기 (M12)", () => {
  const row = (extra: Partial<ImportRow>): ImportRow => ({
    name: "Montes Alpha", producer: "Montes", vintage: 2021, quantity: 2, price_krw: 29000, is_wine: true,
    type: "red", country: "칠레", import_key: "k1", already_imported: false, match: null, checked: true, useMatch: false,
    ...extra,
  });
  const mine = { id: "w-mine", name: "G7", producer: null, vintage: null, type: null, country: null, region: null,
    cover_thumb_url: null, count: 1, avg_rating: 4.5, last_rating: 4.5, last_tasted_at: null };

  it("고른 줄만, 내 와인과 같으면 그 와인에, 아니면 새 와인을 만들어 넣는다", async () => {
    const count = await importToCellar(
      [
        row({ import_key: "k-new" }),
        row({ name: "G7", import_key: "k-match", match: { wine: mine, reason: "exact" }, useMatch: true }),
        row({ name: "와인 오프너", is_wine: false, checked: false, import_key: "k-skip" }),
      ],
      " 와인몰 ",
      "2026-11-01",
    );
    await whenIdle();
    expect(count).toBe(2);
    const items = await db.cellar.toArray();
    expect(items.map((i) => [i.wine?.name, i.quantity, i.price_krw, i.shop, i.purchased_on, i.source]).sort()).toEqual([
      ["G7", 2, 29000, "와인몰", "2026-11-01", "import"],
      ["Montes Alpha", 2, 29000, "와인몰", "2026-11-01", "import"],
    ]);
    const ops = (await db.outbox.orderBy("seq").toArray()).map((e) => e.op);
    expect(ops).toEqual(["cellar-put", "wine-put", "cellar-put", "cellar-put"]); // 새 와인: 항목·와인·연결, 내 와인: 항목
    const keys = (await db.outbox.toArray()).flatMap((e) => (e.op === "cellar-put" && e.patch.import_key ? [e.patch.import_key] : []));
    expect(keys.sort()).toEqual(["k-match", "k-new"]);
  });
});
