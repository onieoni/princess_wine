import { useLiveQuery } from "dexie-react-hooks";
import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage, isTransientError, newId } from "../api";
import TastingRow from "../components/TastingRow";
import { createTasting } from "../lib/actions";
import { db } from "../lib/db";
import { useSyncState } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { loadMoreTastings, refreshLists } from "../lib/merge";

export default function Home() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const sync = useSyncState();
  // 화면은 폰 저장소를 그대로 보여 준다 (연결이 없어도 보임)
  const tastings = useLiveQuery(() => db.tastings.orderBy("tasted_at").reverse().toArray(), []);
  const localPhotos = useLiveQuery(() => db.photos.toCollection().sortBy("createdAt"), []);
  const [cursor, setCursor] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState<string | null>(null);

  const drafts = useMemo(() => tastings?.filter((t) => t.status === "draft") ?? [], [tastings]);
  const done = useMemo(() => tastings?.filter((t) => t.status === "complete") ?? [], [tastings]);
  const thumbs = useMemo(() => {
    const map = new Map<string, { id: string; blob: Blob }>();
    for (const p of localPhotos ?? []) if (!map.has(p.tastingId)) map.set(p.tastingId, p);
    return map;
  }, [localPhotos]);

  const load = useCallback(async () => {
    try {
      const { nextCursor } = await refreshLists();
      setCursor(nextCursor);
      setError(null);
    } catch (err) {
      // 연결이 안 되면 폰에 있는 것만 보여 준다 (위의 연결 표시로 알림)
      if (!isTransientError(err)) setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // 다시 연결되면 목록을 새로 받는다
  useEffect(() => {
    if (sync.reachable) void load();
  }, [sync.reachable, load]);

  // AI 작업(라벨 인식·정리)이 남은 기록이 있으면 끝날 때까지 가끔 다시 받는다
  // (오프라인에서 완료한 기록은 올라간 뒤에 정리되므로 완료 목록도 본다)
  useEffect(() => {
    if (sync.reachable === false || !tastings?.some((t) => t.pending_jobs > 0)) return;
    const timer = window.setTimeout(() => void load(), 3000);
    return () => window.clearTimeout(timer);
  }, [tastings, load, sync.reachable]);

  async function loadMore() {
    if (!cursor) return;
    try {
      setCursor((await loadMoreTastings(cursor)).nextCursor);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function startRecord(file: File | null) {
    const id = newId();
    try {
      setCreating(file ? "사진을 준비하는 중…" : "새 기록을 만드는 중…");
      await createTasting(id, file ? await shrinkImage(file) : null);
      navigate(`/t/${id}`);
    } catch (err) {
      setError(errorMessage(err));
      setCreating(null);
    }
  }

  function onPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] ?? null;
    e.target.value = "";
    if (file) void startRecord(file);
  }

  return (
    <main className="app">
      <header className="top">
        <h1>🍷 와인일기</h1>
        <span className="top-right">
          <SyncBadge />
          <Link to="/status" className="icon-link" aria-label="상태">
            ⚙︎
          </Link>
        </span>
      </header>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {drafts.length > 0 && (
        <section className="section">
          <h2>작성 중 {drafts.length}</h2>
          <div className="list">
            {drafts.map((t) => (
              <TastingRow key={t.id} tasting={t} localThumb={thumbs.get(t.id)} />
            ))}
          </div>
        </section>
      )}

      <section className="section">
        <h2>기록</h2>
        {tastings && done.length === 0 && (
          <p className="empty">
            아직 기록이 없어요.
            <br />
            아래 <b>+</b> 버튼으로 와인 라벨을 찍어 첫 기록을 남겨 보세요.
          </p>
        )}
        <div className="list">
          {done.map((t) => (
            <TastingRow key={t.id} tasting={t} localThumb={thumbs.get(t.id)} />
          ))}
        </div>
        {cursor && sync.reachable !== false && (
          <button type="button" className="secondary" onClick={() => void loadMore()}>
            더 보기
          </button>
        )}
      </section>

      <button type="button" className="text-button" onClick={() => void startRecord(null)} disabled={creating !== null}>
        사진 없이 기록하기
      </button>

      {/* capture를 주지 않아 아이폰에서 '사진 찍기 / 사진 보관함'을 고를 수 있다 */}
      <input ref={fileRef} type="file" accept="image/*" hidden onChange={onPick} />
      <button
        type="button"
        className="fab"
        aria-label="라벨 찍어서 새 기록"
        disabled={creating !== null}
        onClick={() => fileRef.current?.click()}
      >
        +
      </button>

      {creating && (
        <div className="overlay" role="status">
          <span className="spinner" aria-hidden="true" />
          {creating}
        </div>
      )}
    </main>
  );
}

/** 연결 상태와 아직 못 올린 개수. 누르면 상태 화면. */
function SyncBadge() {
  const sync = useSyncState();
  const counts = useLiveQuery(async () => {
    const all = await db.outbox.toArray();
    return { queued: all.filter((e) => !e.failed).length, failed: all.filter((e) => e.failed).length };
  }, []);
  if (!counts) return null;
  let text: string | null = null;
  let warn = false;
  if (counts.failed > 0) {
    text = `⚠︎ 못 올린 것 ${counts.failed}`;
    warn = true;
  } else if (counts.queued > 0) {
    text = sync.reachable === false ? `📴 올릴 것 ${counts.queued}` : `올리는 중 ${counts.queued}`;
  } else if (sync.reachable === false) {
    text = "📴 오프라인";
  }
  if (!text) return null;
  return (
    <Link to="/status" className={`sync-note${warn ? " warn" : ""}`}>
      {text}
    </Link>
  );
}
