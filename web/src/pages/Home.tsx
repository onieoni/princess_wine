import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage, listTastings, newId, putTasting, uploadPhoto, type TastingSummary } from "../api";
import TastingRow from "../components/TastingRow";
import { shrinkImage } from "../lib/image";

const PAGE = 20;

export default function Home() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [drafts, setDrafts] = useState<TastingSummary[]>([]);
  const [done, setDone] = useState<TastingSummary[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [d, c] = await Promise.all([
        listTastings({ status: "draft", limit: 50 }),
        listTastings({ status: "complete", limit: PAGE }),
      ]);
      setDrafts(d.items);
      setDone(c.items);
      setCursor(c.next_cursor);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // 작성 중 기록의 AI 작업이 끝날 때까지 가끔 다시 불러온다
  useEffect(() => {
    if (!drafts.some((t) => t.pending_jobs > 0)) return;
    const timer = window.setTimeout(() => void load(), 3000);
    return () => window.clearTimeout(timer);
  }, [drafts, load]);

  async function loadMore() {
    if (!cursor) return;
    try {
      const page = await listTastings({ status: "complete", cursor, limit: PAGE });
      setDone((prev) => [...prev, ...page.items]);
      setCursor(page.next_cursor);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function startRecord(file: File | null) {
    const id = newId();
    try {
      setCreating(file ? "사진을 올리는 중…" : "새 기록을 만드는 중…");
      await putTasting(id, { tasted_at: new Date().toISOString() });
      if (file) {
        const blob = await shrinkImage(file);
        await uploadPhoto(newId(), id, blob, "label");
      }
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
        <Link to="/status" className="icon-link" aria-label="상태">
          ⚙︎
        </Link>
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
              <TastingRow key={t.id} tasting={t} />
            ))}
          </div>
        </section>
      )}

      <section className="section">
        <h2>기록</h2>
        {loaded && done.length === 0 && (
          <p className="empty">
            아직 기록이 없어요.
            <br />
            아래 <b>+</b> 버튼으로 와인 라벨을 찍어 첫 기록을 남겨 보세요.
          </p>
        )}
        <div className="list">
          {done.map((t) => (
            <TastingRow key={t.id} tasting={t} />
          ))}
        </div>
        {cursor && (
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
