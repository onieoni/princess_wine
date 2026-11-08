import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  PRICE_BAND_LABELS,
  REPURCHASE_LABELS,
  WINE_TYPE_LABELS,
  deleteTasting,
  errorMessage,
  getWine,
  isPending,
  latestJob,
  newId,
  patchWine,
  putWine,
  restructure,
  retryJobs,
  uploadPhoto,
  type PriceBand,
  type Repurchase,
  type TasteField,
  type TastingDetail,
  type TastingPatch,
  type Wine,
  type WinePatch,
  type WineType,
} from "../api";
import AromaTags from "../components/AromaTags";
import InlineText from "../components/InlineText";
import StarRating from "../components/StarRating";
import TasteBars from "../components/TasteBars";
import { shrinkImage } from "../lib/image";
import { useTasting } from "../lib/useTasting";

type Save = (patch: TastingPatch) => Promise<boolean>;

export default function TastingPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data, setData, loadError, notFound, refresh, save, saving, saveError, setSaveError } = useTasting(id);

  if (notFound) {
    return (
      <main className="app">
        <TopBar />
        <p className="empty">없는 기록이에요.</p>
      </main>
    );
  }
  if (!data) {
    return (
      <main className="app">
        <TopBar />
        {loadError ? <p className="error">{loadError}</p> : <p className="empty">불러오는 중…</p>}
      </main>
    );
  }

  async function run(action: () => Promise<TastingDetail>) {
    try {
      setSaveError(null);
      setData(await action());
    } catch (err) {
      setSaveError(errorMessage(err));
    }
  }

  async function complete() {
    if (await save({ status: "complete" })) navigate("/");
  }

  async function remove() {
    if (!window.confirm("이 기록을 지울까요? 사진도 함께 지워지고 되돌릴 수 없어요.")) return;
    try {
      await deleteTasting(id);
      navigate("/");
    } catch (err) {
      setSaveError(errorMessage(err));
    }
  }

  return (
    <main className="app">
      <TopBar status={data.status} saving={saving} />
      {saveError && (
        <p className="error" role="alert">
          {saveError}
        </p>
      )}

      <PhotoSection detail={data} onUploaded={refresh} onError={setSaveError} />
      <WineSection detail={data} save={save} onRetry={() => run(() => retryJobs(id))} onWineEdited={refresh} />

      <section className="card">
        <h2>별점</h2>
        <StarRating value={data.rating} onChange={(rating) => void save({ rating })} />
        {data.rating === null ? (
          <p className="muted">별을 누르거나 끌어서 0.5점 단위로 매겨 주세요.</p>
        ) : (
          !data.user_edited.includes("rating") && <p className="muted">✨ 메모에서 읽은 점수예요. 다르면 고쳐 주세요.</p>
        )}
      </section>

      <NoteSection detail={data} save={save} onRestructure={() => run(() => restructure(id))} onRetry={() => run(() => retryJobs(id))} />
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
          <button type="button" className="primary" disabled={data.rating === null || saving} onClick={() => void complete()}>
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

function TopBar({ status, saving }: { status?: TastingDetail["status"]; saving?: boolean }) {
  return (
    <header className="top">
      <Link to="/" className="back">
        ‹ 목록
      </Link>
      <span className="top-right">
        {saving && <span className="muted">저장 중…</span>}
        {status === "draft" && <span className="badge">작성 중</span>}
      </span>
    </header>
  );
}

// --- 사진 ---
function PhotoSection({
  detail,
  onUploaded,
  onError,
}: {
  detail: TastingDetail;
  onUploaded: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const photo = detail.photos.find((p) => p.kind === "label") ?? detail.photos[0];

  async function onPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploading(true);
    try {
      await uploadPhoto(newId(), detail.id, await shrinkImage(file), "label");
      await onUploaded();
    } catch (err) {
      onError(errorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  return (
    <section className="photo">
      {photo ? (
        <a href={photo.url} target="_blank" rel="noreferrer">
          <img src={photo.url} alt="라벨 사진" />
        </a>
      ) : (
        <button type="button" className="photo-empty" disabled={uploading} onClick={() => fileRef.current?.click()}>
          {uploading ? "올리는 중…" : "📷 라벨 사진 추가"}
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
  onRetry,
  onWineEdited,
}: {
  detail: TastingDetail;
  save: Save;
  onRetry: () => void;
  onWineEdited: () => Promise<void>;
}) {
  const labelJob = latestJob(detail.jobs, "label");
  const [wine, setWine] = useState<Wine | null>(null);
  const [editing, setEditing] = useState(false);
  const brief = detail.wine;

  useEffect(() => {
    if (!brief) {
      setWine(null);
      return;
    }
    let cancelled = false;
    getWine(brief.id)
      .then((w) => !cancelled && setWine(w))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [brief?.id, brief?.name, brief?.producer, brief?.vintage, brief?.type]); // eslint-disable-line react-hooks/exhaustive-deps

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
      ? labelJob?.status === "failed"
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
        <WineForm
          initial={editing ? wine : null}
          onCancel={editing ? () => setEditing(false) : undefined}
          onSubmit={async (patch) => {
            if (editing && wine) {
              setWine(await patchWine(wine.id, patch));
              setEditing(false);
              await onWineEdited();
            } else {
              const created = await putWine(newId(), patch);
              await save({ wine_id: created.id });
            }
          }}
        />
      </section>
    );
  }

  const place = [wine?.country, wine?.region].filter(Boolean).join(" · ");
  return (
    <section className="card">
      <div className="card-head">
        <h2>와인</h2>
        <button type="button" className="text-button" onClick={() => setEditing(true)} disabled={!wine}>
          수정
        </button>
      </div>
      <p className="wine-name">{brief.name || brief.producer}</p>
      <p className="wine-sub">
        {[brief.producer !== brief.name ? brief.producer : null, brief.vintage ?? "NV"].filter(Boolean).join(" · ")}
      </p>
      <dl className="facts">
        {place && (
          <>
            <dt>산지</dt>
            <dd>{place}</dd>
          </>
        )}
        {wine && wine.grapes.length > 0 && (
          <>
            <dt>품종</dt>
            <dd>{wine.grapes.join(", ")}</dd>
          </>
        )}
        {brief.type && (
          <>
            <dt>종류</dt>
            <dd>{WINE_TYPE_LABELS[brief.type]}</dd>
          </>
        )}
        {wine?.abv != null && (
          <>
            <dt>도수</dt>
            <dd>{wine.abv}%</dd>
          </>
        )}
      </dl>
      {wine && wine.tastings.length > 1 && <p className="muted">이 와인을 {wine.tastings.length}번 기록했어요.</p>}
    </section>
  );
}

function WineForm({
  initial,
  onSubmit,
  onCancel,
}: {
  initial: Wine | null;
  onSubmit: (patch: WinePatch) => Promise<void>;
  onCancel?: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [producer, setProducer] = useState(initial?.producer ?? "");
  const [vintage, setVintage] = useState(initial?.vintage ? String(initial.vintage) : "");
  const [type, setType] = useState<WineType | "">(initial?.type ?? "");
  const [country, setCountry] = useState(initial?.country ?? "");
  const [region, setRegion] = useState(initial?.region ?? "");
  const [grapes, setGrapes] = useState(initial?.grapes.join(", ") ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const year = vintage.trim() ? Number(vintage) : null;
    if (year !== null && (!Number.isInteger(year) || year < 1800 || year > 2100)) {
      setError("빈티지는 4자리 연도로 적어 주세요.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSubmit({
        name: name.trim() || null,
        producer: producer.trim() || null,
        vintage: year,
        type: type || null,
        country: country.trim() || null,
        region: region.trim() || null,
        grapes: grapes.split(",").map((g) => g.trim()).filter(Boolean),
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={(e) => void submit(e)}>
      <label>
        와인 이름 *
        <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={200} />
      </label>
      <label>
        생산자
        <input value={producer} onChange={(e) => setProducer(e.target.value)} maxLength={200} />
      </label>
      <div className="form-row">
        <label>
          빈티지
          <input value={vintage} onChange={(e) => setVintage(e.target.value)} inputMode="numeric" placeholder="NV" maxLength={4} />
        </label>
        <label>
          종류
          <select value={type} onChange={(e) => setType(e.target.value as WineType | "")}>
            <option value="">모름</option>
            {(Object.keys(WINE_TYPE_LABELS) as WineType[]).map((t) => (
              <option key={t} value={t}>
                {WINE_TYPE_LABELS[t]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="form-row">
        <label>
          국가
          <input value={country} onChange={(e) => setCountry(e.target.value)} maxLength={100} />
        </label>
        <label>
          지역
          <input value={region} onChange={(e) => setRegion(e.target.value)} maxLength={100} />
        </label>
      </div>
      <label>
        품종 (쉼표로 구분)
        <input value={grapes} onChange={(e) => setGrapes(e.target.value)} placeholder="카베르네 소비뇽, 메를로" />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="secondary" onClick={onCancel}>
            취소
          </button>
        )}
        <button type="submit" className="primary" disabled={busy || !name.trim()}>
          {busy ? "저장 중…" : "저장"}
        </button>
      </div>
    </form>
  );
}

// --- 맛 메모 ---
function NoteSection({
  detail,
  save,
  onRestructure,
  onRetry,
}: {
  detail: TastingDetail;
  save: Save;
  onRestructure: () => void;
  onRetry: () => void;
}) {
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
      {isPending(job) && (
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
