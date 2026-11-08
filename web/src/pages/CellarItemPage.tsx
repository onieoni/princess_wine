import { useLiveQuery } from "dexie-react-hooks";
import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  errorMessage,
  isPending,
  isTransientError,
  latestJob,
  wineStatsText,
  type CellarPatch,
  type WineListItem,
} from "../api";
import TastingRow from "../components/TastingRow";
import WineFacts from "../components/WineFacts";
import WineForm from "../components/WineForm";
import WinePicker from "../components/WinePicker";
import {
  addCellarPhoto,
  createCellarWine,
  deleteCellarItem,
  drinkFromCellar,
  ensureWineCached,
  saveCellarItem,
} from "../lib/actions";
import { db, type LocalCellarItem } from "../lib/db";
import { useObjectUrl, useSyncState } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { refreshCellarItem, refreshWine } from "../lib/merge";
import { formatKrw } from "./CellarPage";

const POLL_MS = 1500;

/** 셀러 항목 하나. 폰 저장소 값을 바로 보여 주고, 연결되면 서버 값을 받아 맞춘다 (라벨 인식 중이면 다시 받는다). */
function useCellarItem(id: string) {
  const data = useLiveQuery(async () => (await db.cellar.get(id)) ?? null, [id]);
  const sync = useSyncState();
  const [gone, setGone] = useState(false);
  const [offline, setOffline] = useState(false);

  const refresh = useCallback(async () => {
    try {
      if ((await refreshCellarItem(id)) === "gone") setGone(true);
      setOffline(false);
    } catch (err) {
      if (isTransientError(err)) setOffline(true);
    }
  }, [id]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!data || data.pending_jobs === 0 || sync.reachable === false) return;
    const timer = window.setTimeout(() => void refresh(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [data, refresh, sync.reachable]);

  return { data, gone, offline };
}

export default function CellarItemPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data, gone, offline } = useCellarItem(id);
  const [error, setError] = useState<string | null>(null);

  if (!data) {
    return (
      <main className="app">
        <TopBar />
        <p className="empty">
          {data === undefined ? "불러오는 중…" : gone ? "셀러에 없는 와인이에요." : offline ? "이 와인은 아직 폰에 없어요. 맥미니에 연결되면 불러올게요." : "불러오는 중…"}
        </p>
      </main>
    );
  }

  const save = (patch: CellarPatch) => void saveCellarItem(id, patch);

  async function drink() {
    if (!data) return;
    navigate(`/t/${await drinkFromCellar(data)}`);
  }

  async function remove() {
    if (!window.confirm("셀러에서 이 와인을 지울까요? 병 사진도 지워지고, 이 와인으로 남긴 기록은 그대로 둬요.")) return;
    try {
      await deleteCellarItem(id);
      navigate("/cellar");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <main className="app">
      <TopBar />
      {error && <p className="error">{error}</p>}

      <CellarPhoto item={data} onError={setError} />
      <CellarWine item={data} onMerged={(otherId) => navigate(`/c/${otherId}`, { replace: true })} />

      <section className="card">
        <h2>보관</h2>
        <div className="qty">
          <span>수량</span>
          <div className="stepper">
            <button type="button" aria-label="한 병 빼기" disabled={data.quantity === 0} onClick={() => save({ quantity: data.quantity - 1 })}>
              −
            </button>
            <strong aria-live="polite">{data.quantity}병</strong>
            <button type="button" aria-label="한 병 더하기" onClick={() => save({ quantity: data.quantity + 1 })}>
              +
            </button>
          </div>
        </div>
        <div className="form">
          <label>
            병당 가격 (원)
            <NumberInput value={data.price_krw} onSave={(price_krw) => save({ price_krw })} />
          </label>
          <div className="form-row">
            <label>
              산 곳
              <TextInput value={data.shop} placeholder="예: 와인앤모어" onSave={(shop) => save({ shop })} />
            </label>
            <label>
              산 날
              <input type="date" value={data.purchased_on ?? ""} onChange={(e) => save({ purchased_on: e.target.value || null })} />
            </label>
          </div>
          <label>
            메모
            <TextInput value={data.memo} placeholder="선물 받음, 특별한 날에…" onSave={(memo) => save({ memo })} />
          </label>
        </div>
        {data.price_krw !== null && <p className="muted small-text">마시면 기록에 가격대가 자동으로 들어가요 ({formatKrw(data.price_krw)}).</p>}
      </section>

      <button type="button" className="primary" disabled={data.quantity === 0} onClick={() => void drink()}>
        🍷 마시기 {data.quantity === 0 ? "(다 마셨어요)" : ""}
      </button>

      {data.drunk.length > 0 && (
        <section className="section">
          <h2>이 셀러에서 마신 기록 {data.drunk.length}</h2>
          <div className="list">
            {data.drunk.map((t) => (
              <TastingRow key={t.id} tasting={t} showDraft />
            ))}
          </div>
        </section>
      )}

      <button type="button" className="text-button danger-text" onClick={() => void remove()}>
        셀러에서 지우기
      </button>
    </main>
  );
}

function TopBar() {
  return (
    <header className="top">
      <Link to="/cellar" className="back">
        ‹ 셀러
      </Link>
    </header>
  );
}

function CellarPhoto({ item, onError }: { item: LocalCellarItem; onError: (m: string) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const local = useLiveQuery(() => db.photos.where("cellarItemId").equals(item.id).sortBy("createdAt"), [item.id]);
  const waiting = local?.[0];
  const localUrl = useObjectUrl(waiting?.blob, waiting?.id);
  const photo = item.photos[0];
  const url = photo?.url ?? item.thumb_url ?? localUrl;

  async function onPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      await addCellarPhoto(item.id, await shrinkImage(file));
    } catch (err) {
      onError(errorMessage(err));
    }
  }

  return (
    <section className="photo">
      {url ? (
        <img src={url} alt="병 사진" />
      ) : (
        <button type="button" className="photo-empty" onClick={() => fileRef.current?.click()}>
          📷 병 사진 추가
        </button>
      )}
      <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => void onPick(e)} />
    </section>
  );
}

function CellarWine({ item, onMerged }: { item: LocalCellarItem; onMerged: (otherId: string) => void }) {
  const [picking, setPicking] = useState(false);
  const brief = item.wine;
  const wine = useLiveQuery(async () => (brief ? ((await db.wines.get(brief.id)) ?? null) : null), [brief?.id]) ?? null;
  const labelJob = latestJob(item.jobs, "label");
  const photoQueued = (useLiveQuery(() => db.photos.where("cellarItemId").equals(item.id).count(), [item.id]) ?? 0) > 0;
  // 같은 와인이 셀러에 이미 있으면 합칠 수 있게
  const twins = useLiveQuery(
    async () => (brief ? (await db.cellar.toArray()).filter((c) => c.id !== item.id && c.wine?.id === brief.id && c.quantity > 0) : []),
    [brief?.id, item.id],
  ) ?? [];

  useEffect(() => {
    if (brief) void refreshWine(brief.id).catch(() => undefined);
  }, [brief?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function pick(w: WineListItem) {
    setPicking(false);
    await ensureWineCached(w);
    await saveCellarItem(item.id, { wine_id: w.id });
  }

  async function merge(other: LocalCellarItem) {
    await saveCellarItem(other.id, { quantity: other.quantity + item.quantity });
    await deleteCellarItem(item.id);
    onMerged(other.id);
  }

  if (picking) {
    return (
      <section className="card">
        <h2>내 와인에서 고르기</h2>
        <WinePicker excludeId={brief?.id} onPick={(w) => void pick(w)} onClose={() => setPicking(false)} />
      </section>
    );
  }

  if (!brief) {
    const reading = isPending(labelJob) || photoQueued;
    return (
      <section className="card">
        <h2>와인</h2>
        {reading ? (
          <p className="loading">
            <span className="spinner" aria-hidden="true" /> {photoQueued ? "사진이 올라가면 라벨을 읽어요…" : "라벨을 읽는 중…"}
          </p>
        ) : (
          <p className="muted">{labelJob?.status === "done" ? "라벨에서 와인을 찾지 못했어요. 직접 입력해 주세요." : "어떤 와인인지 알려 주세요."}</p>
        )}
        <button type="button" className="secondary" onClick={() => setPicking(true)}>
          📋 마셔 본 와인에서 고르기
        </button>
        <WineForm initial={null} onSubmit={(patch) => createCellarWine(item.id, patch)} />
      </section>
    );
  }

  return (
    <section className="card">
      <h2>와인</h2>
      <WineFacts brief={brief} wine={wine} />
      {item.wine_stats && <p className="muted small-text">🍷 {wineStatsText(item.wine_stats)}</p>}
      {twins.map((t) => (
        <div key={t.id} className="history-note">
          <span className="history-main">
            셀러에 같은 와인이 {t.quantity}병 더 있어요{t.shop ? ` (${t.shop})` : ""}.{" "}
            <button type="button" className="text-button" onClick={() => void merge(t)}>
              하나로 합치기
            </button>
          </span>
        </div>
      ))}
      <div className="card-links">
        <Link to={`/w/${brief.id}`} className="more-link">
          와인 상세 보기 ›
        </Link>
        <button type="button" className="text-button" onClick={() => setPicking(true)}>
          다른 와인으로 바꾸기
        </button>
      </div>
    </section>
  );
}

/** 칸을 떠날 때 저장하는 입력 */
function TextInput({ value, placeholder, onSave }: { value: string | null; placeholder?: string; onSave: (v: string | null) => void }) {
  const [draft, setDraft] = useState(value ?? "");
  useEffect(() => setDraft(value ?? ""), [value]);
  return (
    <input
      type="text"
      value={draft}
      placeholder={placeholder}
      maxLength={100}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => draft.trim() !== (value ?? "") && onSave(draft.trim() || null)}
    />
  );
}

function NumberInput({ value, onSave }: { value: number | null; onSave: (v: number | null) => void }) {
  const [draft, setDraft] = useState(value === null ? "" : String(value));
  useEffect(() => setDraft(value === null ? "" : String(value)), [value]);
  return (
    <input
      type="text"
      inputMode="numeric"
      value={draft}
      placeholder="예: 25000"
      onChange={(e) => setDraft(e.target.value.replace(/[^\d]/g, ""))}
      onBlur={() => {
        const next = draft ? Math.min(100_000_000, Number(draft)) : null;
        if (next !== value) onSave(next);
      }}
    />
  );
}
