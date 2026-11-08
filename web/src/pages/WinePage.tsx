import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  PRICE_BAND_LABELS,
  REPURCHASE_LABELS,
  formatDate,
  isTransientError,
  newId,
  type TasteField,
  type WineTasting,
} from "../api";
import StarRating from "../components/StarRating";
import RatingChart from "../components/RatingChart";
import TasteBars from "../components/TasteBars";
import WineFacts from "../components/WineFacts";
import WineForm from "../components/WineForm";
import { createTasting, editWine } from "../lib/actions";
import { db } from "../lib/db";
import { isDeletedLocally, refreshWine, toBrief } from "../lib/merge";

const TASTE_FIELDS: TasteField[] = ["sweetness", "acidity", "tannin", "body", "finish"];

/** 와인 상세: 와인 정보, 이 와인의 시음 기록, 기록들의 평균 맛 프로필과 자주 나온 향 */
export default function WinePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const wine = useLiveQuery(async () => (await db.wines.get(id)) ?? null, [id]);
  // 폰에 있는 기록 (아직 안 올라간 수정이 반영된 값)
  const local = useLiveQuery(() => db.tastings.filter((t) => t.wine?.id === id).toArray(), [id]);
  const deleting = useLiveQuery(() => db.outbox.filter((e) => e.op === "delete").toArray(), []);
  const [status, setStatus] = useState<"loading" | "ok" | "gone" | "offline">("loading");
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    setStatus("loading");
    refreshWine(id)
      .then(setStatus)
      .catch((err: unknown) => setStatus(isTransientError(err) ? "offline" : "ok"));
  }, [id]);

  const tastings = useMemo(() => {
    const gone = new Set((deleting ?? []).map((e) => e.id));
    const byId = new Map<string, WineTasting>();
    for (const t of wine?.tastings ?? []) {
      if (!gone.has(t.id) && !isDeletedLocally(t.id)) byId.set(t.id, withProfileDefaults(t));
    }
    for (const t of local ?? []) {
      // 상세까지 받은 기록은 폰 값이 최신. 요약만 있으면 서버의 맛 프로필 위에 요약을 덮는다
      const server = byId.get(t.id);
      byId.set(t.id, t.full || !server ? t : { ...server, ...summaryOf(t) });
    }
    return [...byId.values()].sort((a, b) => Date.parse(b.tasted_at) - Date.parse(a.tasted_at));
  }, [wine, local, deleting]);

  const profile = useMemo(() => averageProfile(tastings), [tastings]);
  const aromas = useMemo(() => aromaCounts(tastings), [tastings]);
  const ratings = tastings.map((t) => t.rating).filter((r): r is number => r !== null);
  const avgRating = ratings.length ? ratings.reduce((a, b) => a + b, 0) / ratings.length : null;

  async function tasteAgain() {
    const tid = newId();
    await createTasting(tid, null, id);
    navigate(`/t/${tid}`);
  }

  if (!wine) {
    const message =
      wine === undefined || status === "loading"
        ? "불러오는 중…"
        : status === "offline"
          ? "이 와인은 아직 폰에 없어요. 맥미니에 연결되면 불러올게요."
          : "없는 와인이에요.";
    return (
      <main className="app">
        <TopBar />
        <p className="empty">{message}</p>
      </main>
    );
  }

  const cover = wine.cover_url ?? wine.cover_thumb_url;
  return (
    <main className="app">
      <TopBar />

      {cover && (
        <section className="photo">
          <a href={cover} target="_blank" rel="noreferrer">
            <img src={cover} alt="라벨 사진" />
          </a>
        </section>
      )}

      <section className="card">
        <div className="card-head">
          <h2>와인</h2>
          {!editing && (
            <button type="button" className="text-button" onClick={() => setEditing(true)}>
              수정
            </button>
          )}
        </div>
        {editing ? (
          <WineForm
            initial={wine}
            onCancel={() => setEditing(false)}
            onSubmit={async (patch) => {
              await editWine(wine.id, patch);
              setEditing(false);
            }}
          />
        ) : (
          <WineFacts brief={toBrief(wine)} wine={wine} />
        )}
        {(wine.cellar_quantity ?? 0) > 0 && (
          <Link to="/cellar" className="more-link">
            🍾 셀러에 {wine.cellar_quantity}병 있어요 ›
          </Link>
        )}
      </section>

      <section className="card">
        <h2>내 평가</h2>
        <div className="wine-score">
          <StarRating value={avgRating === null ? null : Math.round(avgRating * 2) / 2} size="sm" />
          <span>
            {avgRating === null ? "별점 없음" : `평균 ${avgRating.toFixed(1)}`} · {tastings.length}번 기록
          </span>
        </div>
        {ratings.length >= 2 && <RatingChart tastings={tastings} />}
        {profile.count > 0 && (
          <>
            <p className="muted small-text">
              {profile.count > 1 ? `기록 ${profile.count}개의 평균 맛이에요.` : "기록한 맛이에요."}
            </p>
            <TasteBars values={profile.values} />
          </>
        )}
        {aromas.length > 0 && (
          <div className="tags">
            {aromas.map(([tag, n]) => (
              <span key={tag} className="tag readonly">
                {tag}
                {n > 1 && <small> ×{n}</small>}
              </span>
            ))}
          </div>
        )}
      </section>

      <section className="section">
        <h2>시음 기록 {tastings.length}</h2>
        <div className="list">
          {tastings.map((t) => (
            <Link key={t.id} to={`/t/${t.id}`} className="row tasting-entry">
              <span className="row-body">
                <span className="row-meta">
                  <span className="entry-date">{formatDate(t.tasted_at)}</span>
                  {t.status === "draft" && <span className="badge">작성 중</span>}
                </span>
                <span className="row-meta">
                  {t.rating !== null ? <StarRating value={t.rating} size="sm" /> : <span className="muted">별점 없음</span>}
                  {t.price_band && <span className="muted">{PRICE_BAND_LABELS[t.price_band]}</span>}
                  {t.repurchase && <span className="muted">{REPURCHASE_LABELS[t.repurchase]}</span>}
                </span>
                {t.summary && <span className="entry-summary">{t.summary}</span>}
                {t.aromas.length > 0 && <span className="row-sub">{t.aromas.join(" · ")}</span>}
              </span>
              <span className="chevron" aria-hidden="true">
                ›
              </span>
            </Link>
          ))}
        </div>
      </section>

      <button type="button" className="secondary" onClick={() => void tasteAgain()}>
        🍷 이 와인 또 기록하기
      </button>
    </main>
  );
}

function TopBar() {
  const navigate = useNavigate();
  return (
    <header className="top">
      <button
        type="button"
        className="back text-button"
        onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/"))}
      >
        ‹ 뒤로
      </button>
      <Link to="/" className="muted plain-link">
        목록
      </Link>
    </header>
  );
}

/** 예전 서버(0.5)에서 받아 폰에 저장된 와인에는 맛 프로필이 없을 수 있다 */
function withProfileDefaults(t: WineTasting): WineTasting {
  const out = { ...t, aromas: t.aromas ?? [], food_pairing: t.food_pairing ?? null };
  for (const f of TASTE_FIELDS) out[f] = t[f] ?? null;
  return out;
}

function summaryOf(t: WineTasting) {
  const { status, tasted_at, rating, repurchase, price_band, summary, wine, thumb_url, pending_jobs } = t;
  return { status, tasted_at, rating, repurchase, price_band, summary, wine, thumb_url, pending_jobs };
}

/** 값이 있는 기록만으로 항목별 평균 (막대는 정수 칸이라 반올림) */
function averageProfile(tastings: WineTasting[]) {
  const values = {} as Record<TasteField, number | null>;
  let count = 0;
  for (const t of tastings) if (TASTE_FIELDS.some((f) => t[f] !== null)) count += 1;
  for (const field of TASTE_FIELDS) {
    const nums = tastings.map((t) => t[field]).filter((v): v is number => v !== null);
    values[field] = nums.length ? Math.round(nums.reduce((a, b) => a + b, 0) / nums.length) : null;
  }
  return { values, count };
}

/** 향 태그를 많이 나온 순서로 */
function aromaCounts(tastings: WineTasting[]): [string, number][] {
  const counts = new Map<string, number>();
  for (const t of tastings) for (const a of t.aromas) counts.set(a, (counts.get(a) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12);
}
