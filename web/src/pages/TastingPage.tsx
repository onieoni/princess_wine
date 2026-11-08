import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  PRICE_BAND_LABELS,
  REPURCHASE_LABELS,
  errorMessage,
  formatShortDate,
  isPending,
  latestJob,
  similarWines,
  wineStatsText,
  wineSubtitle,
  wineTitle,
  type PriceBand,
  type Repurchase,
  type TasteField,
  type TastingDetail,
  type TastingPatch,
  type WineCandidate,
  type WineHistory,
  type WineListItem,
} from "../api";
import AromaTags from "../components/AromaTags";
import InlineText from "../components/InlineText";
import StarRating from "../components/StarRating";
import TasteBars from "../components/TasteBars";
import WineFacts from "../components/WineFacts";
import WineForm from "../components/WineForm";
import WinePicker from "../components/WinePicker";
import {
  addPhoto,
  createWine,
  deleteTasting,
  editWine,
  ensureWineCached,
  requestRetry,
  requestStructure,
  restoreCellarBottle,
} from "../lib/actions";
import { db, type OutboxEntry } from "../lib/db";
import { useObjectUrl, useSyncState } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { refreshWine } from "../lib/merge";
import { useTasting } from "../lib/useTasting";

type Save = (patch: TastingPatch) => Promise<boolean>;

export default function TastingPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data, pending, gone, fetching, offline, loadError, save } = useTasting(id);
  const [error, setError] = useState<string | null>(null);

  if (!data) {
    // 폰에 없고 서버에서도 받지 못한 기록
    const message =
      data === undefined || (fetching && !gone)
        ? "불러오는 중…"
        : gone
          ? "없는 기록이에요."
          : offline
            ? "이 기록은 아직 폰에 없어요. 맥미니에 연결되면 불러올게요."
            : (loadError ?? "불러오지 못했어요.");
    return (
      <main className="app">
        <TopBar />
        <p className="empty">{message}</p>
      </main>
    );
  }

  const live = pending.filter((e) => !e.failed);
  const queuedPhoto = live.some((e) => e.op === "photo");

  async function complete() {
    if (await save({ status: "complete" })) navigate("/");
  }

  async function remove() {
    if (!window.confirm("이 기록을 지울까요? 사진도 함께 지워지고 되돌릴 수 없어요.")) return;
    // 셀러에서 '마시기'로 시작한 기록이면 셀러 수량을 되돌릴지 묻는다
    const cellarId = data?.cellar_item_id ?? null;
    const restore = cellarId !== null && window.confirm("셀러에서 마시기로 시작한 기록이에요. 셀러 수량도 1병 되돌릴까요?");
    try {
      await deleteTasting(id);
      if (restore && cellarId) await restoreCellarBottle(cellarId);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <main className="app">
      <TopBar status={data.status} pending={pending} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!data.full && offline && <p className="muted center">연결되면 이 기록의 전체 내용을 불러와요.</p>}

      <PhotoSection detail={data} onError={setError} />
      <WineSection
        detail={data}
        save={save}
        photoQueued={queuedPhoto}
        wineSyncing={live.some((e) => e.op === "wine-put" || e.op === "wine-patch" || (e.op === "tasting" && "wine_id" in e.patch))}
        onRetry={() => void requestRetry(id)}
      />

      <section className="card">
        <h2>별점</h2>
        <StarRating value={data.rating} onChange={(rating) => void save({ rating })} />
        {data.rating === null ? (
          <p className="muted">별을 누르거나 끌어서 0.5점 단위로 매겨 주세요.</p>
        ) : (
          !data.user_edited.includes("rating") && <p className="muted">✨ 메모에서 읽은 점수예요. 다르면 고쳐 주세요.</p>
        )}
      </section>

      <NoteSection
        detail={data}
        save={save}
        noteQueued={live.some((e) => e.op === "tasting" && "note" in e.patch)}
        onRestructure={() => void requestStructure(id)}
        onRetry={() => void requestRetry(id)}
      />
      <TasteSection detail={data} save={save} />

      <section className="card">
        <h2>가격대</h2>
        <div className="choice">
          {(Object.keys(PRICE_BAND_LABELS) as PriceBand[]).map((key) => (
            <button
              key={key}
              type="button"
              className={data.price_band === key ? "selected" : ""}
              aria-pressed={data.price_band === key}
              onClick={() => void save({ price_band: data.price_band === key ? null : key })}
            >
              {PRICE_BAND_LABELS[key]}
            </button>
          ))}
        </div>
        {data.price_band !== null && !data.user_edited.includes("price_band") && (
          <p className="muted">✨ 메모에서 읽은 가격대예요. 다르면 고쳐 주세요.</p>
        )}
      </section>

      <section className="card">
        <h2>또 살까요?</h2>
        <div className="choice">
          {(Object.keys(REPURCHASE_LABELS) as Repurchase[]).map((key) => (
            <button
              key={key}
              type="button"
              className={data.repurchase === key ? "selected" : ""}
              aria-pressed={data.repurchase === key}
              onClick={() => void save({ repurchase: data.repurchase === key ? null : key })}
            >
              {REPURCHASE_LABELS[key]}
            </button>
          ))}
        </div>
      </section>

      <section className="card">
        <h2>마신 날</h2>
        <input
          type="date"
          className="date-input"
          value={toDateInput(data.tasted_at)}
          onChange={(e) => {
            const next = fromDateInput(e.target.value, data.tasted_at);
            if (next) void save({ tasted_at: next });
          }}
        />
      </section>

      {data.status === "draft" ? (
        <div className="actions">
          <button type="button" className="primary" disabled={data.rating === null} onClick={() => void complete()}>
            기록 완료
          </button>
          {data.rating === null && <p className="muted center">별점을 매기면 완료할 수 있어요.</p>}
        </div>
      ) : (
        <p className="muted center">✓ 완료된 기록이에요. 고치면 바로 저장돼요.</p>
      )}

      <button type="button" className="text-button danger-text" onClick={() => void remove()}>
        이 기록 지우기
      </button>
    </main>
  );
}

function TopBar({ status, pending = [] }: { status?: TastingDetail["status"]; pending?: OutboxEntry[] }) {
  const sync = useSyncState();
  const failed = pending.some((e) => e.failed);
  const queued = pending.some((e) => !e.failed);
  return (
    <header className="top">
      <Link to="/" className="back">
        ‹ 목록
      </Link>
      <span className="top-right">
        {failed ? (
          <Link to="/status" className="sync-note warn">
            ⚠︎ 못 올린 것 있음
          </Link>
        ) : (
          queued && (
            <span className="sync-note">{sync.reachable === false ? "📴 폰에 저장됨" : "올리는 중…"}</span>
          )
        )}
        {status === "draft" && <span className="badge">작성 중</span>}
      </span>
    </header>
  );
}

// --- 사진 ---
function PhotoSection({ detail, onError }: { detail: TastingDetail; onError: (message: string) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [preparing, setPreparing] = useState(false);
  const photo = detail.photos.find((p) => p.kind === "label") ?? detail.photos[0];
  // 아직 서버에 올라가지 않은 사진은 폰에 있는 것을 보여 준다
  const local = useLiveQuery(() => db.photos.where("tastingId").equals(detail.id).sortBy("createdAt"), [detail.id]);
  const waiting = local?.[0];
  const localUrl = useObjectUrl(waiting?.blob, waiting?.id);
  const sync = useSyncState();

  async function onPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setPreparing(true);
    try {
      await addPhoto(detail.id, await shrinkImage(file), "label");
    } catch (err) {
      onError(errorMessage(err));
    } finally {
      setPreparing(false);
    }
  }

  return (
    <section className="photo">
      {photo ? (
        <a href={photo.url} target="_blank" rel="noreferrer">
          <img src={photo.url} alt="라벨 사진" />
        </a>
      ) : localUrl ? (
        <figure className="photo-local">
          <img src={localUrl} alt="라벨 사진" />
          <figcaption>{sync.reachable === false ? "📴 연결되면 올라가요" : "올리는 중…"}</figcaption>
        </figure>
      ) : (
        <button type="button" className="photo-empty" disabled={preparing} onClick={() => fileRef.current?.click()}>
          {preparing ? "사진을 준비하는 중…" : "📷 라벨 사진 추가"}
        </button>
      )}
      <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => void onPick(e)} />
    </section>
  );
}

// --- 와인 정보 ---
function WineSection({
  detail,
  save,
  photoQueued,
  wineSyncing,
  onRetry,
}: {
  detail: TastingDetail;
  save: Save;
  photoQueued: boolean;
  /** 와인 입력·연결이 아직 서버에 안 올라감 (그동안은 서버에 후보를 묻지 않는다) */
  wineSyncing: boolean;
  onRetry: () => void;
}) {
  const labelJob = latestJob(detail.jobs, "label");
  const [editing, setEditing] = useState(false);
  const [picking, setPicking] = useState(false);
  const brief = detail.wine;
  const wine = useLiveQuery(async () => (brief ? ((await db.wines.get(brief.id)) ?? null) : null), [brief?.id]) ?? null;

  useEffect(() => {
    if (brief) void refreshWine(brief.id).catch(() => undefined);
  }, [brief?.id, brief?.name, brief?.producer, brief?.vintage, brief?.type]); // eslint-disable-line react-hooks/exhaustive-deps

  async function pick(item: WineListItem) {
    setPicking(false);
    await ensureWineCached(item);
    await save({ wine_id: item.id });
  }

  if (picking) {
    return (
      <section className="card">
        <h2>내 와인에서 고르기</h2>
        <WinePicker excludeId={brief?.id} onPick={(w) => void pick(w)} onClose={() => setPicking(false)} />
      </section>
    );
  }

  if (!brief && isPending(labelJob)) {
    return (
      <section className="card">
        <h2>와인</h2>
        <p className="loading">
          <span className="spinner" aria-hidden="true" /> 라벨을 읽는 중…
        </p>
      </section>
    );
  }

  if (!brief || editing) {
    const message = !brief
      ? photoQueued
        ? "사진이 올라가면 라벨을 읽어요. 지금 직접 입력해도 돼요."
        : labelJob?.status === "failed"
          ? "라벨을 읽지 못했어요."
          : labelJob?.status === "done"
            ? "라벨에서 와인 정보를 찾지 못했어요. 직접 입력해 주세요."
            : "와인 정보를 입력해 주세요."
      : null;
    return (
      <section className="card">
        <h2>와인</h2>
        {message && <p className="muted">{message}</p>}
        {!brief && labelJob?.status === "failed" && (
          <button type="button" className="secondary" onClick={onRetry}>
            라벨 다시 읽기
          </button>
        )}
        {!brief && (
          <button type="button" className="secondary" onClick={() => setPicking(true)}>
            📋 마셔 본 와인에서 고르기
          </button>
        )}
        <WineForm
          initial={editing ? wine : null}
          onCancel={editing ? () => setEditing(false) : undefined}
          onSubmit={async (patch) => {
            if (editing && wine) {
              await editWine(wine.id, patch);
              setEditing(false);
            } else {
              await createWine(detail.id, patch);
            }
          }}
        />
      </section>
    );
  }

  // 서버가 알려 준 재시음 정보가 폰에 저장된 와인 정보보다 최신이다
  const count = detail.wine_history ? detail.wine_history.others_count + 1 : (wine?.tastings.length ?? 0);
  return (
    <section className="card">
      <div className="card-head">
        <h2>와인</h2>
        <button type="button" className="text-button" onClick={() => setEditing(true)} disabled={!wine}>
          수정
        </button>
      </div>
      <WineFacts brief={brief} wine={wine} />
      <HistoryNote history={detail.wine_history ?? null} wineId={brief.id} />
      {detail.status === "draft" && (detail.wine_history?.others_count ?? 0) === 0 && (
        <Candidates wineId={brief.id} ready={!wineSyncing} onPick={(w) => void pick(w)} />
      )}
      <div className="card-links">
        <Link to={`/w/${brief.id}`} className="more-link">
          {count > 1 ? `이 와인 기록 ${count}개 모아 보기 ›` : "와인 상세 보기 ›"}
        </Link>
        <button type="button" className="text-button" onClick={() => setPicking(true)}>
          다른 와인으로 바꾸기
        </button>
      </div>
    </section>
  );
}

/** 전에 마신 와인이에요 · 지난번 4.0점 (8월 12일) · 이번이 3번째 */
function HistoryNote({ history, wineId }: { history: WineHistory | null; wineId: string }) {
  if (!history || (history.others_count === 0 && history.other_vintages.length === 0)) return null;
  const rating = (r: number | null) => (r !== null ? `${r.toFixed(1)}점` : "별점 없음");
  let main: string | null = null;
  if (history.last) {
    main = `전에 마신 와인이에요 · 지난번 ${rating(history.last.rating)} (${formatShortDate(history.last.tasted_at)}) · 이번이 ${history.previous_count + 1}번째`;
    if (history.others_count >= 2 && history.avg_rating !== null) main += ` · 평균 ${history.avg_rating.toFixed(1)}`;
  } else if (history.others_count > 0) {
    main = `이 와인을 이 뒤에 ${history.others_count}번 더 기록했어요`;
  }
  return (
    <div className="history-note">
      {main && (
        <Link to={`/w/${wineId}`} className="history-main">
          🍷 {main}
        </Link>
      )}
      {history.other_vintages.map((v) => (
        <Link key={v.id} to={`/w/${v.id}`} className="history-vintage">
          {v.vintage ?? "NV"} 빈티지를 {v.last_rating !== null ? `${v.last_rating.toFixed(1)}점으로 ` : ""}마셨어요
          {v.count > 1 ? ` (${v.count}번)` : ""} ›
        </Link>
      ))}
    </div>
  );
}

const REASON_LABELS: Record<WineCandidate["reason"], string> = {
  same: "같은 와인 같아요",
  other_vintage: "다른 빈티지",
  similar: "비슷한 와인",
};

/** 라벨 인식이 새 와인을 만들었을 때, 비슷한 내 와인을 후보로 보여 준다 (자동으로 합치지 않음). */
function Candidates({
  wineId,
  ready,
  onPick,
}: {
  wineId: string;
  ready: boolean;
  onPick: (wine: WineListItem) => void;
}) {
  const [items, setItems] = useState<WineCandidate[] | null>(null);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    setItems(null);
    if (!ready) return; // 직접 입력한 와인이 서버에 올라간 뒤에 묻는다
    let alive = true;
    similarWines(wineId)
      .then((found) => alive && setItems(found))
      .catch(() => alive && setItems([])); // 오프라인이면 보여 주지 않음
    return () => {
      alive = false;
    };
  }, [wineId, ready]);

  if (dismissed || !items || items.length === 0) return null;
  return (
    <div className="candidates">
      <p className="candidates-title">혹시 이 와인인가요?</p>
      {items.map((c) => (
        <div key={c.wine.id} className="candidate">
          <span className="candidate-body">
            <span className="row-title">{wineTitle(c.wine)}</span>
            <span className="row-sub">
              {[wineSubtitle(c.wine), REASON_LABELS[c.reason]].filter(Boolean).join(" · ")}
            </span>
            <span className="muted small-text">{wineStatsText(c.wine)}</span>
          </span>
          <button type="button" className="secondary small" onClick={() => onPick(c.wine)}>
            이 와인으로
          </button>
        </div>
      ))}
      <button type="button" className="text-button" onClick={() => setDismissed(true)}>
        아니에요, 새 와인이에요
      </button>
    </div>
  );
}

// --- 맛 메모 ---
function NoteSection({
  detail,
  save,
  noteQueued,
  onRestructure,
  onRetry,
}: {
  detail: TastingDetail;
  save: Save;
  noteQueued: boolean;
  onRestructure: () => void;
  onRetry: () => void;
}) {
  const sync = useSyncState();
  const serverNote = detail.note ?? "";
  const [draft, setDraft] = useState(serverNote);
  const lastServer = useRef(serverNote);

  // 입력 중이 아니면(초안이 이전 서버 값과 같으면) 서버 값을 따라간다
  useEffect(() => {
    if (draft === lastServer.current) setDraft(serverNote);
    lastServer.current = serverNote;
  }, [serverNote]); // eslint-disable-line react-hooks/exhaustive-deps

  const job = latestJob(detail.jobs, "structure");
  const dirty = draft.trim() !== serverNote;

  return (
    <section className="card">
      <h2>맛 메모</h2>
      <textarea
        className="note"
        rows={5}
        maxLength={2000}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="향, 맛, 같이 먹은 음식, 점수, 산 가격, 또 살지… 자유롭게 적어 주세요."
      />
      <p className="muted small-text">⌨️ 키보드의 🎤 버튼을 누르면 말로 입력할 수 있어요.</p>
      <button type="button" className="primary" disabled={!dirty || !draft.trim()} onClick={() => void save({ note: draft.trim() })}>
        저장하고 AI로 정리
      </button>
      {noteQueued && !dirty && (
        <p className="muted">
          {sync.reachable === false ? "📴 폰에 저장했어요. 맥미니에 연결되면 AI가 정리해요." : "메모를 올리는 중…"}
        </p>
      )}
      {!noteQueued && isPending(job) && (
        <p className="loading">
          <span className="spinner" aria-hidden="true" /> AI가 정리하는 중…
        </p>
      )}
      {job?.status === "failed" && (
        <p className="error">
          정리하지 못했어요.{" "}
          <button type="button" className="text-button" onClick={onRetry}>
            다시 시도
          </button>
        </p>
      )}
      {!dirty && serverNote && job?.status === "done" && (
        <button type="button" className="text-button" onClick={onRestructure}>
          다시 정리하기
        </button>
      )}
    </section>
  );
}

// --- AI 정리 결과 ---
function TasteSection({ detail, save }: { detail: TastingDetail; save: Save }) {
  const values: Record<TasteField, number | null> = {
    sweetness: detail.sweetness,
    acidity: detail.acidity,
    tannin: detail.tannin,
    body: detail.body,
    finish: detail.finish,
  };
  const hasAny =
    Object.values(values).some((v) => v !== null) || detail.aromas.length > 0 || detail.food_pairing || detail.summary;
  if (!hasAny && !detail.note) return null;

  return (
    <section className="card">
      <h2>맛 정리</h2>
      <p className="muted small-text">✨ 메모를 AI가 정리했어요. 눌러서 고칠 수 있고, 고친 항목은 다시 정리해도 그대로예요.</p>
      <label className="field">
        한 줄 총평
        <InlineText value={detail.summary} onSave={(summary) => void save({ summary })} placeholder="한 줄로 남겨 보세요" maxLength={300} />
      </label>
      <TasteBars values={values} onChange={(field, value) => void save({ [field]: value })} />
      <div className="field">
        향·맛
        <AromaTags tags={detail.aromas} onChange={(aromas) => void save({ aromas })} />
      </div>
      <label className="field">
        같이 먹은 음식
        <InlineText value={detail.food_pairing} onSave={(food_pairing) => void save({ food_pairing })} placeholder="예: 스테이크" />
      </label>
    </section>
  );
}

// --- 날짜 ---
function toDateInput(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function fromDateInput(value: string, previousIso: string): string | null {
  const [y, m, d] = value.split("-").map(Number);
  if (!y || !m || !d) return null;
  const prev = new Date(previousIso);
  return new Date(y, m - 1, d, prev.getHours(), prev.getMinutes()).toISOString();
}
