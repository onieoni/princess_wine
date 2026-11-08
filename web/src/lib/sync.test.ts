// 폰 저장소와 업로드 대기열: 연결이 없을 때 쌓고, 연결되면 순서대로 보내고, 서버 값과 맞추는지.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TastingDetail, Wine } from "../api";
import { createTasting, createWine, deleteTasting, saveTasting, addPhoto } from "./actions";
import { db } from "./db";
import { emptyTasting, forgetDeletedForTests, mergeServerDetail, mergeSummaries, refreshLists } from "./merge";
import { resetSyncForTests, syncNow, syncStore, whenIdle } from "./sync";

type Call = { method: string; path: string; body: unknown };
type Reply = Response | "network";
type Handler = (call: Call) => Reply | Promise<Reply>;

let calls: Call[] = [];

function server(handler: Handler) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const body = typeof init?.body === "string" ? JSON.parse(init.body) : (init?.body ?? null);
      const call = { method: init?.method ?? "GET", path: String(input), body };
      calls.push(call);
      const reply = await handler(call);
      if (reply === "network") throw new TypeError("fetch failed");
      return reply;
    }),
  );
}

const offline = () => server(() => "network");
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function detail(id: string, extra: Partial<TastingDetail> = {}): TastingDetail {
  const { synced: _s, full: _f, ...base } = emptyTasting(id, "2026-11-08T10:00:00Z");
  return { ...base, ...extra };
}

function wine(id: string, name: string): Wine {
  return {
    id, name, producer: null, vintage: null, country: null, region: null, grapes: [], type: null, abv: null,
    cover_thumb_url: null, tastings: [], created_at: "2026-11-08T10:00:00Z", updated_at: "2026-11-08T10:00:00Z",
  };
}

/** 받은 PUT 내용을 그대로 반영해 돌려주는 간단한 서버 */
function echoServer(extra: (call: Call) => Reply | undefined = () => undefined) {
  const store = new Map<string, TastingDetail>();
  server((call) => {
    const custom = extra(call);
    if (custom) return custom;
    const m = call.path.match(/^\/api\/tastings\/([^/?]+)$/);
    if (m && call.method === "PUT") {
      // 실제 서버처럼 wine_id는 와인 요약(wine)으로 돌려준다
      const { wine_id, ...rest } = call.body as { wine_id?: string };
      const next = { ...(store.get(m[1]) ?? detail(m[1])), ...rest } as TastingDetail;
      if (wine_id !== undefined) next.wine = wine_id ? { id: wine_id, name: null, producer: null, vintage: null, type: null } : null;
      store.set(m[1], next);
      return json(next);
    }
    if (m && call.method === "GET") return store.has(m[1]) ? json(store.get(m[1])) : json({ detail: "없는 기록입니다" }, 404);
    if (m && call.method === "DELETE") return store.delete(m[1]) ? new Response(null, { status: 204 }) : json({}, 404);
    const photo = call.path.match(/^\/api\/photos\/([^/?]+)$/);
    if (photo) return json({ id: photo[1], kind: "label" }, 201);
    return json({ detail: "not found" }, 404);
  });
  return store;
}

const routes = () => calls.map((c) => `${c.method} ${c.path}`);

beforeEach(async () => {
  resetSyncForTests();
  forgetDeletedForTests();
  calls = [];
  await Promise.all(db.tables.map((t) => t.clear()));
});

afterEach(async () => {
  await whenIdle();
  resetSyncForTests();
  vi.unstubAllGlobals();
});

describe("연결이 없을 때", () => {
  it("저장한 것이 폰에 바로 보이고, 같은 기록의 연속 수정은 하나로 합친다", async () => {
    offline();
    await createTasting("t1", null);
    await whenIdle();
    await saveTasting("t1", { rating: 4 });
    await whenIdle();
    await saveTasting("t1", { acidity: 3 });
    await whenIdle();

    const rec = await db.tastings.get("t1");
    expect(rec?.rating).toBe(4);
    expect(rec?.acidity).toBe(3);
    expect(rec?.user_edited.sort()).toEqual(["acidity", "rating"]);
    expect(rec?.synced).toBe(false);

    const queue = await db.outbox.toArray();
    expect(queue).toHaveLength(1);
    expect(queue[0]).toMatchObject({ op: "tasting", patch: { rating: 4, acidity: 3 } });
    expect(syncStore.get().reachable).toBe(false);
  });

  it("연결 오류가 나면 기다렸다 다시 보내고, 뒤의 것도 순서대로 기다린다", async () => {
    offline();
    await createTasting("t1", null);
    await createTasting("t2", null);
    await whenIdle();
    const [first] = await db.outbox.orderBy("seq").toArray();
    expect(first.tries).toBeGreaterThan(0);
    expect(first.nextAt).toBeGreaterThan(Date.now());
    expect(routes().every((r) => r === "PUT /api/tastings/t1")).toBe(true); // t2는 보내지 않음
  });
});

describe("연결되면", () => {
  it("순서대로 보내고, 사진은 올라간 것을 확인한 뒤에 폰에서 지운다", async () => {
    offline();
    await createTasting("t1", new Blob(["jpeg"], { type: "image/jpeg" }));
    await saveTasting("t1", { rating: 4.5, note: "체리 향" });
    await whenIdle();
    expect(await db.photos.count()).toBe(1);

    calls = [];
    const store = echoServer();
    await syncNow({ resetBackoff: true });
    await whenIdle();

    expect(routes()).toEqual([
      "PUT /api/tastings/t1",
      expect.stringMatching(/^PUT \/api\/photos\//),
      "GET /api/tastings/t1",
      "PUT /api/tastings/t1",
    ]);
    expect(store.get("t1")).toMatchObject({ rating: 4.5, note: "체리 향" });
    expect(await db.outbox.count()).toBe(0);
    expect(await db.photos.count()).toBe(0);
    const rec = await db.tastings.get("t1");
    expect(rec).toMatchObject({ synced: true, rating: 4.5, note: "체리 향" });
    expect(syncStore.get().lastSyncAt).not.toBeNull();
  });

  it("서버가 거절한 것은 표시만 하고 다음 것은 계속 보낸다", async () => {
    offline();
    await createTasting("bad", null);
    await createTasting("ok", null);
    await whenIdle();

    echoServer((call) =>
      call.path === "/api/tastings/bad" && call.method === "PUT" ? json({ detail: "입력값 오류" }, 422) : undefined,
    );
    await syncNow({ resetBackoff: true });
    await whenIdle();

    const queue = await db.outbox.toArray();
    expect(queue).toHaveLength(1);
    expect(queue[0]).toMatchObject({ id: "bad", failed: "입력값 오류" });
    expect((await db.tastings.get("ok"))?.synced).toBe(true);
  });

  it("서버에 같은 와인이 이미 있으면, 기록이 서버의 와인을 가리키도록 바꿔서 보낸다", async () => {
    offline();
    await createTasting("t1", null);
    await createWine("t1", { name: "G7" });
    await whenIdle();
    const localWineId = (await db.tastings.get("t1"))?.wine?.id;
    expect(localWineId).toBeTruthy();

    echoServer((call) =>
      call.path.startsWith("/api/wines/") && call.method === "PUT" ? json(wine("server-wine", "G7")) : undefined,
    );
    await syncNow({ resetBackoff: true });
    await whenIdle();

    const lastPut = calls.filter((c) => c.path === "/api/tastings/t1" && c.method === "PUT").at(-1);
    expect(lastPut?.body).toEqual({ wine_id: "server-wine" });
    expect((await db.tastings.get("t1"))?.wine?.id).toBe("server-wine");
    expect(await db.wines.get(localWineId!)).toBeUndefined();
    expect(await db.wines.get("server-wine")).toBeTruthy();
  });
});

describe("기록 삭제", () => {
  it("올리지 못한 기록을 지우면 폰의 사진과 대기열도 지우고, 서버에는 삭제만 보낸다", async () => {
    offline();
    await createTasting("t1", new Blob(["jpeg"]));
    await saveTasting("t1", { rating: 3 });
    await whenIdle();

    await deleteTasting("t1");
    await whenIdle();
    expect(await db.tastings.get("t1")).toBeUndefined();
    expect(await db.photos.count()).toBe(0);
    const queue = await db.outbox.toArray();
    expect(queue.map((e) => e.op)).toEqual(["delete"]); // 보내려다 실패한 적이 있어서 혹시 몰라 삭제를 보낸다

    calls = [];
    echoServer();
    await syncNow({ resetBackoff: true });
    await whenIdle();
    expect(routes()).toEqual(["DELETE /api/tastings/t1"]); // 서버에 없으면(404) 지운 것으로 본다
    expect(await db.outbox.count()).toBe(0);
  });

  it("삭제 전에 출발한 서버 응답이 늦게 와도 지운 기록을 되살리지 않는다", async () => {
    const store = echoServer();
    await createTasting("t1", null);
    await whenIdle();
    const before = { items: [{ ...store.get("t1")! }], next_cursor: null };

    await deleteTasting("t1");
    await whenIdle();
    expect(await db.outbox.count()).toBe(0); // 삭제까지 서버에 올라감
    // 삭제 전에 받은 목록·상세가 이제 도착
    await mergeSummaries(before.items);
    await mergeServerDetail(before.items[0]);
    expect(await db.tastings.get("t1")).toBeUndefined();
  });

  it("한 번도 보내지 않은 기록은 폰에서만 지운다", async () => {
    // 아직 한 번도 보내지 않은 기록 (다음 보낼 시각이 1분 뒤)
    await db.tastings.put(emptyTasting("t1", "2026-11-08T10:00:00Z"));
    await db.outbox.add({ op: "tasting", id: "t1", patch: { rating: 3 }, tastingId: "t1", createdAt: 0, tries: 0, nextAt: Date.now() + 60_000, failed: null });
    offline();
    await deleteTasting("t1");
    await whenIdle();
    expect(await db.outbox.count()).toBe(0);
    expect(routes()).toEqual([]);
  });
});

describe("서버 값과 맞추기", () => {
  it("서버에서 받은 값 위에 아직 못 보낸 수정을 덧씌운다", async () => {
    offline();
    await db.tastings.put({ ...emptyTasting("t1", "2026-11-08T10:00:00Z"), synced: true });
    await saveTasting("t1", { rating: 4.5 });
    await whenIdle();

    await mergeServerDetail(detail("t1", { rating: null, acidity: 3, summary: "AI 총평" }));
    const rec = await db.tastings.get("t1");
    expect(rec).toMatchObject({ rating: 4.5, acidity: 3, summary: "AI 총평" });
  });

  it("목록을 받으면 서버에서 사라진 기록만 폰에서 지운다", async () => {
    await db.tastings.bulkPut([
      { ...emptyTasting("gone", "2026-11-08T09:00:00Z"), synced: true },
      { ...emptyTasting("local-only", "2026-11-08T09:00:00Z") },
      { ...emptyTasting("kept", "2026-11-08T09:00:00Z"), synced: true },
    ]);
    server((call) =>
      call.path.includes("status=draft")
        ? json({ items: [{ ...detail("kept"), photos: undefined }], next_cursor: null })
        : json({ items: [], next_cursor: null }),
    );
    await refreshLists();
    const ids = (await db.tastings.toArray()).map((t) => t.id).sort();
    expect(ids).toEqual(["kept", "local-only"]);
  });
});

it("사진을 나중에 추가해도 대기열로 올라간다", async () => {
  offline();
  await db.tastings.put({ ...emptyTasting("t1", "2026-11-08T10:00:00Z"), synced: true });
  await addPhoto("t1", new Blob(["jpeg"]));
  await whenIdle();
  expect((await db.outbox.toArray()).map((e) => e.op)).toEqual(["photo"]);
});
