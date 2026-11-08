import { useMemo, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import {
  PRICE_BAND_LABELS,
  REPURCHASE_LABELS,
  errorMessage,
  formatShortDate,
  isTransientError,
  lookupPhoto,
  newId,
  wineStatsText,
  wineSubtitle,
  wineTitle,
  type LookupMatch,
  type LookupResult,
  type WineListItem,
} from "../api";
import StarRating from "../components/StarRating";
import { createCellarItem, createTasting, ensureWineCached } from "../lib/actions";
import { useObjectUrl } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { searchWines, useWineIndex } from "../lib/wineIndex";

const SHOWN_TASTINGS = 5;

/** 매장에서 찾아보기: 병을 찍으면 내가 마셔 본 와인인지, 몇 점을 줬는지 보여 준다. 기록은 만들지 않는다. */
export default function LookupPage() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [photo, setPhoto] = useState<{ id: string; blob: Blob } | null>(null);
  const photoUrl = useObjectUrl(photo?.blob, photo?.id);
  const [phase, setPhase] = useState<"idle" | "reading" | "done" | "error">("idle");
  const [result, setResult] = useState<LookupResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);

  async function onPick(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setPhase("reading");
    setResult(null);
    setError(null);
    setSearching(false);
    try {
      const blob = await shrinkImage(file);
      setPhoto({ id: newId(), blob });
      setResult(await lookupPhoto(blob));
      setPhase("done");
    } catch (err) {
      setError(
        isTransientError(err)
          ? "맥미니에 연결할 수 없어요. 아래에서 이름으로 폰에 있는 내 와인을 찾아볼 수 있어요."
          : errorMessage(err),
      );
      setPhase("error");
      setSearching(true);
    }
  }

  /** 이 와인 기록하기: 찍은 사진을 라벨 사진으로 쓰고, 아는 와인이면 바로 연결한다. */
  async function record(match?: LookupMatch) {
    const id = newId();
    if (match) await ensureWineCached(match);
    await createTasting(id, photo?.blob ?? null, match?.id);
    navigate(`/t/${id}`);
  }

  /** 셀러에 넣기: 찍은 사진을 병 사진으로 쓰고, 마셔 본 와인이면 바로 연결한다 (아니면 라벨 인식이 채움). */
  async function toCellar(match?: LookupMatch) {
    const id = newId();
    if (match) await ensureWineCached(match);
    await createCellarItem(id, match ? { wine_id: match.id } : {}, photo?.blob ?? null);
    navigate(`/c/${id}`);
  }

  const retake = () => fileRef.current?.click();

  return (
    <main className="app">
      <header className="top">
        <h1>매장에서 찾아보기</h1>
      </header>

      {/* 매장에서는 바로 카메라가 열리게 */}
      <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={(e) => void onPick(e)} />

      {phase === "idle" && (
        <section className="card lookup-hero">
          <h2>🔍 매장에서 찾아보기</h2>
          <p className="muted">병 라벨을 찍으면 마셔 본 와인인지, 몇 점을 줬는지 보여 드려요. 기록은 만들지 않아요.</p>
          <button type="button" className="primary" onClick={retake}>
            📷 라벨 찍기
          </button>
        </section>
      )}

      {photoUrl && phase !== "idle" && (
        <figure className="lookup-photo">
          <img src={photoUrl} alt="찍은 라벨" />
        </figure>
      )}

      {phase === "reading" && (
        <p className="loading center">
          <span className="spinner" aria-hidden="true" /> 라벨을 읽는 중…
        </p>
      )}

      {phase === "error" && error && <p className="error">{error}</p>}

      {phase === "done" && result && <LookupResultView result={result} onRecord={(m) => void record(m)} />}

      {phase === "done" && result?.label && (
        <button type="button" className="secondary" onClick={() => void toCellar(result.exact ?? undefined)}>
          🍾 이 병을 셀러에 넣기
        </button>
      )}

      {phase !== "idle" && phase !== "reading" && (
        <button type="button" className="secondary" onClick={retake}>
          📷 다시 찍기
        </button>
      )}

      {searching ? (
        <NameSearch
          onOpen={async (w) => {
            await ensureWineCached(w); // 오프라인이어도 와인 화면이 열리게
            navigate(`/w/${w.id}`);
          }}
        />
      ) : (
        <button type="button" className="text-button" onClick={() => setSearching(true)}>
          이름으로 찾기
        </button>
      )}
    </main>
  );
}

function LookupResultView({ result, onRecord }: { result: LookupResult; onRecord: (match?: LookupMatch) => void }) {
  if (!result.label) {
    return <p className="empty">라벨을 읽지 못했어요. 라벨이 잘 보이게 다시 찍어 주세요.</p>;
  }
  const label = result.label;
  const known = result.exact !== null;
  return (
    <>
      <p className="muted small-text center">
        읽은 라벨: {[label.name, label.producer !== label.name ? label.producer : null, label.vintage ?? "NV"].filter(Boolean).join(" · ")}
      </p>

      {result.exact ? (
        <MatchCard match={result.exact} title="🍷 마셔 본 와인이에요" highlight onRecord={() => onRecord(result.exact!)} />
      ) : (
        <section className="card match">
          <p className="match-title">✨ 처음 보는 와인이에요</p>
          <p className="wine-name">{label.name}</p>
          <p className="wine-sub">
            {[label.producer, [label.country, label.region].filter(Boolean).join(" · ")].filter(Boolean).join(" · ")}
          </p>
          {label.grapes.length > 0 && <p className="muted small-text">{label.grapes.join(", ")}</p>}
          <button type="button" className="primary" onClick={() => onRecord()}>
            이 와인 기록하기
          </button>
        </section>
      )}

      {result.other_vintages.length > 0 && (
        <section className="section">
          <h2>{known ? "다른 빈티지" : "다른 빈티지는 마셔 봤어요"}</h2>
          {result.other_vintages.map((m) => (
            <MatchCard key={m.id} match={m} onRecord={() => onRecord(m)} />
          ))}
        </section>
      )}

      {result.similar.length > 0 && (
        <section className="section">
          <h2>혹시 이 와인인가요?</h2>
          {result.similar.map((m) => (
            <MatchCard key={m.id} match={m} onRecord={() => onRecord(m)} />
          ))}
        </section>
      )}
    </>
  );
}

function MatchCard({
  match,
  title,
  highlight,
  onRecord,
}: {
  match: LookupMatch;
  title?: string;
  highlight?: boolean;
  onRecord: () => void;
}) {
  const shown = match.tastings.slice(0, SHOWN_TASTINGS);
  const rest = match.tastings.length - shown.length;
  return (
    <section className={`card match${highlight ? " highlight" : ""}`}>
      {title && <p className="match-title">{title}</p>}
      <div className="match-head">
        {match.cover_thumb_url && <img className="row-thumb" src={match.cover_thumb_url} alt="" />}
        <div className="row-body">
          <span className="row-title">{wineTitle(match)}</span>
          {wineSubtitle(match) && <span className="row-sub">{wineSubtitle(match)}</span>}
        </div>
      </div>
      <div className="wine-score">
        {match.avg_rating !== null && <StarRating value={Math.round(match.avg_rating * 2) / 2} size="sm" />}
        <span>{wineStatsText(match)}</span>
      </div>
      {(match.cellar_quantity ?? 0) > 0 && <p className="muted small-text">🍾 셀러에 {match.cellar_quantity}병 있어요</p>}
      {shown.length > 0 && (
        <ul className="match-tastings">
          {shown.map((t) => (
            <li key={t.id}>
              <Link to={`/t/${t.id}`}>
                <span className="match-date">{formatShortDate(t.tasted_at)}</span>
                {t.rating !== null ? <StarRating value={t.rating} size="sm" /> : <span className="muted">별점 없음</span>}
                {t.price_band && <span className="muted">{PRICE_BAND_LABELS[t.price_band]}</span>}
                {t.repurchase && <span className="muted">{REPURCHASE_LABELS[t.repurchase]}</span>}
                {t.summary && <span className="match-summary">{t.summary}</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="match-actions">
        <Link to={`/w/${match.id}`} className="more-link">
          {rest > 0 ? `기록 ${match.tastings.length}개 모두 보기 ›` : "와인 상세 ›"}
        </Link>
        <button type="button" className="secondary small" onClick={onRecord}>
          이 와인 기록하기
        </button>
      </div>
    </section>
  );
}

/** 이름으로 찾기: 폰에 저장된 내 와인 목록에서 찾는다 (매장에서 연결이 안 될 때). */
function NameSearch({ onOpen }: { onOpen: (wine: WineListItem) => void }) {
  const { items, offline } = useWineIndex();
  const [query, setQuery] = useState("");
  const found = useMemo(() => (query.trim() ? searchWines(items, query).slice(0, 20) : []), [items, query]);
  return (
    <section className="card">
      <h2>이름으로 찾기</h2>
      <input
        type="search"
        className="search-input"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="와인 이름이나 생산자"
        aria-label="와인 이름으로 찾기"
      />
      {offline && <p className="muted small-text">📴 폰에 저장된 내 와인 목록에서 찾고 있어요.</p>}
      {query.trim() && found.length === 0 && <p className="muted">마셔 본 와인 중에는 없어요.</p>}
      <ul className="picker-list">
        {found.map((w) => (
          <li key={w.id}>
            <button type="button" onClick={() => onOpen(w)}>
              <span className="row-title">{wineTitle(w)}</span>
              {wineSubtitle(w) && <span className="row-sub">{wineSubtitle(w)}</span>}
              <span className="muted small-text">{wineStatsText(w)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
