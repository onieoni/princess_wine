import { useLiveQuery } from "dexie-react-hooks";
import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage, isTransientError, newId, wineTitle, type TastingSummary } from "../api";
import CalendarView from "../components/CalendarView";
import TastingRow from "../components/TastingRow";
import { createTasting } from "../lib/actions";
import { db } from "../lib/db";
import { useObjectUrl, useSyncState } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { loadMoreTastings, refreshLists } from "../lib/merge";
import { refreshWineIndex } from "../lib/wineIndex";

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
  const [sheet, setSheet] = useState(false);

  // 내 와인 목록을 폰에 저장해 둔다 (매장에서 연결이 안 될 때 이름으로 찾기)
  useEffect(() => {
    void refreshWineIndex().catch(() => undefined);
  }, []);

  const drafts = useMemo(() => tastings?.filter((t) => t.status === "draft") ?? [], [tastings]);
  const done = useMemo(() => tastings?.filter((t) => t.status === "complete") ?? [], [tastings]);
  const thumbs = useMemo(() => {
    const map = new Map<string, { id: string; blob: Blob }>();
    for (const p of localPhotos ?? []) if (p.tastingId && !map.has(p.tastingId)) map.set(p.tastingId, p);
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

  // 끊겼다가 다시 연결되면 목록을 새로 받는다
  const wasReachable = useRef(sync.reachable);
  useEffect(() => {
    if (sync.reachable && wasReachable.current === false) void load();
    wasReachable.current = sync.reachable;
  }, [sync.reachable, load]);

  // AI 작업(라벨 인식·정리)이 남은 기록이 있으면 끝날 때까지 가끔 다시 받는다
  // (오프라인에서 완료한 기록은 올라간 뒤에 정리되므로 완료 목록도 본다)
  useEffect(() => {
    if (sync.reachable === false || !tastings?.some((t) => t.pending_jobs > 0)) return;
    const timer = window.setTimeout(() => void load(), 3000);
    return () => window.clearTimeout(timer);
  }, [tastings, load, sync.reachable]);

  const [view, setView] = useState<View>(loadView);

  // 스크롤해서 목록 끝이 보이면 다음 쪽을 받는다
  const loadingMore = useRef(false);
  const [moreBusy, setMoreBusy] = useState(false);
  const loadMore = useCallback(async () => {
    if (!cursor || loadingMore.current) return;
    loadingMore.current = true;
    setMoreBusy(true);
    try {
      setCursor((await loadMoreTastings(cursor)).nextCursor);
    } catch (err) {
      if (!isTransientError(err)) setError(errorMessage(err));
    } finally {
      loadingMore.current = false;
      setMoreBusy(false);
    }
  }, [cursor]);

  const sentinel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = sentinel.current;
    if (!el || !cursor || sync.reachable === false) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) void loadMore();
    }, { rootMargin: "400px" });
    observer.observe(el);
    return () => observer.disconnect();
  }, [cursor, sync.reachable, loadMore, view]); // 달력에서 목록으로 돌아오면 다시 지켜본다

  function changeView(next: View) {
    setView(next);
    try {
      localStorage.setItem(VIEW_KEY, next);
    } catch {
      // 저장이 안 되면 이번에만 적용
    }
  }

  const months = useMemo(() => groupByMonth(done), [done]);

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
        <div className="section-head">
          <h2>기록</h2>
          {done.length > 0 && (
            <div className="view-toggle" role="group" aria-label="보기 방식">
              <button type="button" aria-pressed={view === "list"} onClick={() => changeView("list")}>
                목록
              </button>
              <button type="button" aria-pressed={view === "gallery"} onClick={() => changeView("gallery")}>
                사진
              </button>
              <button type="button" aria-pressed={view === "calendar"} onClick={() => changeView("calendar")}>
                달력
              </button>
            </div>
          )}
        </div>
        {tastings && done.length === 0 && (
          <p className="empty">
            아직 기록이 없어요.
            <br />
            아래 <b>+</b> 버튼으로 와인 라벨을 찍어 첫 기록을 남겨 보세요.
          </p>
        )}
        {view === "calendar" && tastings ? (
          <CalendarView tastings={tastings} thumbs={thumbs} />
        ) : view === "list" ? (
          months.map((m) => (
            <div key={m.label} className="month">
              <h3 className="month-label">
                {m.label} <small>{m.items.length}</small>
              </h3>
              <div className="list">
                {m.items.map((t) => (
                  <TastingRow key={t.id} tasting={t} localThumb={thumbs.get(t.id)} />
                ))}
              </div>
            </div>
          ))
        ) : (
          <div className="gallery">
            {done.map((t) => (
              <GalleryItem key={t.id} tasting={t} localThumb={thumbs.get(t.id)} />
            ))}
          </div>
        )}
        {view !== "calendar" && (
          <div ref={sentinel} className="sentinel">
            {moreBusy && <span className="muted">더 불러오는 중…</span>}
          </div>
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
        aria-label="새 기록 또는 찾아보기"
        disabled={creating !== null}
        onClick={() => setSheet(true)}
      >
        +
      </button>

      {sheet && (
        <div className="sheet-backdrop" onClick={() => setSheet(false)}>
          <div className="sheet" role="dialog" aria-label="무엇을 할까요?" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setSheet(false);
                fileRef.current?.click();
              }}
            >
              📷 라벨 찍어서 기록하기
            </button>
            <button type="button" className="secondary sheet-option" onClick={() => navigate("/cellar")}>
              🍾 셀러에서 고르기
              <small>사 둔 와인을 골라 '마시기'로 기록 시작</small>
            </button>
            <button type="button" className="secondary sheet-option" onClick={() => navigate("/lookup")}>
              🔍 매장에서 찾아보기
              <small>마셔 본 와인인지, 몇 점이었는지 보기 (기록은 안 해요)</small>
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setSheet(false);
                void startRecord(null);
              }}
            >
              사진 없이 기록하기
            </button>
            <button type="button" className="text-button" onClick={() => setSheet(false)}>
              취소
            </button>
          </div>
        </div>
      )}

      {creating && (
        <div className="overlay" role="status">
          <span className="spinner" aria-hidden="true" />
          {creating}
        </div>
      )}
    </main>
  );
}

type View = "list" | "gallery" | "calendar";
const VIEW_KEY = "home-view";

function loadView(): View {
  try {
    const saved = localStorage.getItem(VIEW_KEY);
    return saved === "gallery" || saved === "calendar" ? saved : "list";
  } catch {
    return "list";
  }
}

/** 마신 달별로 묶는다 (목록은 이미 최신순) */
function groupByMonth(items: TastingSummary[]) {
  const months: { label: string; items: TastingSummary[] }[] = [];
  for (const t of items) {
    const d = new Date(t.tasted_at);
    const label = `${d.getFullYear()}년 ${d.getMonth() + 1}월`;
    const last = months[months.length - 1];
    if (last?.label === label) last.items.push(t);
    else months.push({ label, items: [t] });
  }
  return months;
}

/** 사진 보기의 한 칸: 라벨 사진과 별점 */
function GalleryItem({ tasting, localThumb }: { tasting: TastingSummary; localThumb?: { id: string; blob: Blob } }) {
  const localUrl = useObjectUrl(localThumb?.blob, localThumb?.id);
  const thumb = tasting.thumb_url ?? localUrl;
  return (
    <Link to={`/t/${tasting.id}`} className="gallery-item" aria-label={wineTitle(tasting.wine)}>
      {thumb ? (
        <img src={thumb} alt="" loading="lazy" />
      ) : (
        <span className="gallery-placeholder">{wineTitle(tasting.wine)}</span>
      )}
      {tasting.rating !== null && <span className="gallery-rating">★ {tasting.rating.toFixed(1)}</span>}
    </Link>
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
