// 업로드 대기열(outbox)을 서버로 순서대로 보낸다.
// 연결이 안 되면 기다렸다가(2초부터 두 배씩, 최대 1분) 다시 보내고,
// 서버가 거절한 것은 따로 표시해서 상태 화면에서 다시 보내거나 버릴 수 있게 한다.
import {
  ApiError,
  deleteCellarItem,
  deleteTasting,
  errorMessage,
  isTransientError,
  patchWine,
  putCellarItem,
  putTasting,
  putWine,
  restructure,
  retryJobs,
  setReachabilityListener,
  uploadPhoto,
  type TastingDetail,
} from "../api";
import { db, getMeta, setMeta, type OutboxEntry, type OutboxOp } from "./db";
import { mergeCellarDetail, mergeServerDetail, refreshCellarItem, refreshTasting, remapWine, saveWine } from "./merge";

// --- 화면에 보여 줄 상태 ---
export type SyncState = {
  /** 맥미니에 닿는지 (null = 아직 모름) */
  reachable: boolean | null;
  syncing: boolean;
  /** 폰의 변경이 모두 서버에 올라간 것을 마지막으로 확인한 시각 */
  lastSyncAt: number | null;
  /** 마지막 연결 오류 */
  lastError: string | null;
};

let state: SyncState = { reachable: null, syncing: false, lastSyncAt: null, lastError: null };
const listeners = new Set<() => void>();

function setState(patch: Partial<SyncState>) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener());
}

export const syncStore = {
  get: () => state,
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
};

setReachabilityListener((reachable) => {
  const was = state.reachable;
  if (was !== reachable) setState({ reachable, lastError: reachable ? null : state.lastError });
  if (reachable && was !== true) void syncNow({ resetBackoff: true }); // 다시 연결되면 바로 보낸다
});

// --- 대기열 ---
let inflight: number | null = null;

/** 지금 보내는 중인 항목 번호 (그 항목은 합치거나 지우지 않는다) */
export const inflightSeq = () => inflight;

export function backoffMs(tries: number): number {
  return Math.min(60_000, 2_000 * 2 ** Math.max(0, tries - 1));
}

/** 대기열에 넣는다. 맨 끝이 같은 기록의 수정이면 하나로 합친다 (별점·막대를 여러 번 눌러도 한 번만 보냄). */
export async function enqueue(op: OutboxOp, tastingId: string | null, cellarItemId: string | null = null): Promise<void> {
  await db.transaction("rw", db.outbox, async () => {
    if (op.op === "tasting" || op.op === "cellar-put") {
      const tail = await db.outbox.orderBy("seq").last();
      if (tail && tail.op === op.op && tail.id === op.id && !tail.failed && tail.seq !== inflight) {
        const merged = { ...tail.patch, ...op.patch };
        await db.outbox
          .where("seq")
          .equals(tail.seq!)
          .modify((e) => {
            if (e.op === "tasting" || e.op === "cellar-put") e.patch = merged;
          });
        return;
      }
    }
    await db.outbox.add({ ...op, tastingId, cellarItemId, createdAt: Date.now(), tries: 0, nextAt: 0, failed: null });
  });
}

/** 보낼 다음 항목. 기다려야 하면 그 시각, 없으면 null. */
async function takeNext(): Promise<OutboxEntry | number | null> {
  return db.transaction("rw", db.outbox, async () => {
    const entry = await db.outbox.orderBy("seq").filter((e) => !e.failed).first();
    if (!entry) return null;
    if (entry.nextAt > Date.now()) return entry.nextAt;
    inflight = entry.seq!;
    entry.tries += 1;
    await db.outbox.update(entry.seq!, { tries: entry.tries });
    return entry;
  });
}

/** 보낸 항목을 지우고, 서버 응답을 같은 트랜잭션에서 폰에 반영한다. */
async function finish(entry: OutboxEntry, after?: () => Promise<void>) {
  await db.transaction("rw", [db.outbox, db.tastings, db.wines, db.photos, db.cellar], async () => {
    await db.outbox.delete(entry.seq!);
    inflight = null;
    await after?.();
  });
}

const notFound = (err: unknown) => err instanceof ApiError && err.status === 404;

async function send(entry: OutboxEntry): Promise<void> {
  switch (entry.op) {
    case "tasting": {
      const detail = await putTasting(entry.id, entry.patch);
      await finish(entry, () => mergeServerDetail(detail));
      return;
    }
    case "photo": {
      const photo = await db.photos.get(entry.id);
      if (photo) await uploadPhoto(photo.id, { tastingId: photo.tastingId, cellarItemId: photo.cellarItemId }, photo.blob, photo.kind);
      // 서버에 올라간 것을 확인한 뒤에만 폰에서 지운다
      await finish(entry, async () => {
        await db.photos.delete(entry.id);
      });
      if (photo?.tastingId) await refreshTasting(photo.tastingId).catch(() => undefined);
      if (photo?.cellarItemId) await refreshCellarItem(photo.cellarItemId).catch(() => undefined);
      return;
    }
    case "cellar-put": {
      const detail = await putCellarItem(entry.id, entry.patch);
      await finish(entry, () => mergeCellarDetail(detail));
      return;
    }
    case "cellar-delete": {
      try {
        await deleteCellarItem(entry.id);
      } catch (err) {
        if (!notFound(err)) throw err; // 이미 없으면 지운 것과 같다
      }
      await finish(entry);
      return;
    }
    case "wine-put": {
      const wine = await putWine(entry.id, entry.patch);
      await finish(entry, async () => {
        if (wine.id !== entry.id) await remapWine(entry.id, wine.id);
        await saveWine(wine);
      });
      return;
    }
    case "wine-patch": {
      const wine = await patchWine(entry.id, entry.patch);
      await finish(entry, () => saveWine(wine));
      return;
    }
    case "delete": {
      try {
        await deleteTasting(entry.id);
      } catch (err) {
        if (!notFound(err)) throw err; // 이미 없으면 지운 것과 같다
      }
      await finish(entry);
      return;
    }
    case "structure":
    case "retry": {
      let detail: TastingDetail | null = null;
      try {
        detail = entry.op === "structure" ? await restructure(entry.id) : await retryJobs(entry.id);
      } catch (err) {
        if (!notFound(err)) throw err;
      }
      await finish(entry, detail ? () => mergeServerDetail(detail) : undefined);
      return;
    }
  }
}

// --- 보내기 ---
let running = false;
let rerun = false;
let timer: ReturnType<typeof setTimeout> | null = null;

function schedule(at: number) {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => {
    timer = null;
    void syncNow();
  }, Math.max(0, at - Date.now()));
}

async function drain(): Promise<void> {
  for (;;) {
    const next = await takeNext();
    if (next === null) {
      if (state.reachable) {
        const now = Date.now();
        setState({ lastSyncAt: now });
        await setMeta("lastSyncAt", now);
      }
      return;
    }
    if (typeof next === "number") {
      schedule(next);
      return;
    }
    try {
      await send(next);
    } catch (err) {
      inflight = null;
      if (isTransientError(err)) {
        const at = Date.now() + backoffMs(next.tries);
        await db.outbox.update(next.seq!, { nextAt: at });
        setState({ lastError: errorMessage(err) });
        schedule(at);
        return; // 앞의 것이 안 가면 뒤의 것도 기다린다 (순서 유지)
      }
      await db.outbox.update(next.seq!, { failed: errorMessage(err) });
      // 거절된 수정이 빠진 상태로 다시 맞춘다
      if (next.tastingId) await refreshTasting(next.tastingId).catch(() => undefined);
      if (next.cellarItemId) await refreshCellarItem(next.cellarItemId).catch(() => undefined);
    }
  }
}

const active = new Set<Promise<void>>();

/** 대기열을 지금 보낸다. 이미 보내는 중이면 끝난 뒤 한 번 더 확인한다. */
export function syncNow(opts: { resetBackoff?: boolean } = {}): Promise<void> {
  const run = runSync(opts);
  active.add(run);
  void run.finally(() => active.delete(run)).catch(() => undefined);
  return run;
}

async function runSync(opts: { resetBackoff?: boolean }): Promise<void> {
  if (opts.resetBackoff) {
    await db.outbox.filter((e) => !e.failed && e.nextAt > 0).modify({ nextAt: 0 });
  }
  if (running) {
    rerun = true;
    return;
  }
  running = true;
  setState({ syncing: true });
  try {
    do {
      rerun = false;
      await drain();
    } while (rerun);
  } catch (err) {
    // 폰 저장소 오류 같은 예상 못 한 문제. 대기열은 그대로 두고 다음 기회에 다시 보낸다
    inflight = null;
    console.error("동기화 오류", err);
    setState({ lastError: errorMessage(err) });
  } finally {
    running = false;
    setState({ syncing: false });
  }
}

/** 지금 하고 있는 보내기가 모두 끝날 때까지 기다린다 (테스트용) */
export async function whenIdle(): Promise<void> {
  while (active.size > 0) await Promise.allSettled([...active]);
}

/** 사용자가 무언가 저장한 직후 */
export function kick(): void {
  void syncNow({ resetBackoff: true });
}

// --- 거절된 항목 ---
export async function retryFailed(seq: number): Promise<void> {
  await db.outbox.update(seq, { failed: null, nextAt: 0 });
  kick();
}

export async function discardFailed(seq: number): Promise<void> {
  const entry = await db.outbox.get(seq);
  if (!entry) return;
  await db.transaction("rw", [db.outbox, db.photos], async () => {
    await db.outbox.delete(seq);
    if (entry.op === "photo") await db.photos.delete(entry.id);
  });
  if (entry.tastingId) await refreshTasting(entry.tastingId).catch(() => undefined);
  if (entry.cellarItemId) await refreshCellarItem(entry.cellarItemId).catch(() => undefined);
}

// --- 시작 ---
let started = false;

/** 앱을 열 때, 화면으로 돌아올 때, 인터넷이 다시 연결될 때 보낸다. */
export function startSync(): void {
  if (started) return;
  started = true;
  window.addEventListener("online", () => void syncNow({ resetBackoff: true }));
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") void syncNow({ resetBackoff: true });
  });
  void getMeta<number>("lastSyncAt").then((at) => at && setState({ lastSyncAt: at }));
  // 브라우저가 저장 공간이 부족할 때 폰의 기록을 지우지 않도록 요청
  void navigator.storage?.persist?.().catch(() => undefined);
  void syncNow({ resetBackoff: true });
}

/** 테스트용: 모듈 상태 초기화 */
export function resetSyncForTests(): void {
  if (timer) clearTimeout(timer);
  timer = null;
  running = false;
  rerun = false;
  inflight = null;
  state = { reachable: null, syncing: false, lastSyncAt: null, lastError: null };
}
