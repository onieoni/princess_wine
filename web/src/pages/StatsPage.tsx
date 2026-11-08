import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import {
  PRICE_BAND_LABELS,
  errorMessage,
  getStats,
  wineSubtitle,
  wineTitle,
  type StatGroup,
  type Stats,
  type StatsPeriod,
} from "../api";
import InsightCard from "../components/InsightCard";
import MonthChart from "../components/MonthChart";
import TasteBars from "../components/TasteBars";
import { db } from "../lib/db";
import {
  PERIODS,
  PERIOD_LABELS,
  VALUE_MIN_RATINGS,
  loadSavedStats,
  priceText,
  roundedTaste,
  saveStats,
  searchLink,
  valueRanking,
} from "../lib/stats";

type Loaded = { stats: Stats; savedAt: number | null }; // savedAt: 폰에 보관해 둔 통계를 보여 줄 때 그 시각

function formatSavedAt(ms: number): string {
  return new Date(ms).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" });
}

/** 분석 탭: AI 취향 분석(M14), 기간별 통계와 가성비 순위(M13). 동기화·백업 같은 상태는 ⚙︎에서. */
export default function StatsPage() {
  const [params, setParams] = useSearchParams();
  const period = (PERIODS as string[]).includes(params.get("period") ?? "") ? (params.get("period") as StatsPeriod) : "all";
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const pending = useLiveQuery(() => db.outbox.count(), []) ?? 0;

  useEffect(() => {
    let alive = true;
    let fresh = false;
    setLoading(true);
    setError(null);
    // 보관해 둔 통계를 먼저 보여 주고, 새로 받으면 바꾼다
    void loadSavedStats(period).then((saved) => {
      if (alive && saved && !fresh) setLoaded({ stats: saved.stats, savedAt: saved.savedAt });
    });
    getStats(period)
      .then((stats) => {
        if (!alive) return;
        fresh = true;
        setLoaded({ stats, savedAt: null });
        void saveStats(stats);
      })
      .catch((err: unknown) => alive && setError(errorMessage(err)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [period]);

  const current = loaded?.stats.period === period ? loaded : null;
  const stats = current?.stats ?? null;

  return (
    <main className="app">
      <header className="top">
        <h1>분석</h1>
        <Link to="/status" className="icon-link" aria-label="상태 (동기화·백업·서버)" title="상태">
          ⚙︎
        </Link>
      </header>

      <InsightCard />

      <h2 className="section-title">기록 통계</h2>
      <div className="view-toggle period-toggle" role="group" aria-label="기간">
        {PERIODS.map((p) => (
          <button key={p} type="button" aria-pressed={period === p} onClick={() => setParams(p === "all" ? {} : { period: p }, { replace: true })}>
            {PERIOD_LABELS[p]}
          </button>
        ))}
      </div>

      {error && current?.savedAt && <p className="muted small-text">맥미니에 연결되지 않아 {formatSavedAt(current.savedAt)}에 받은 통계를 보여 드려요.</p>}
      {error && !current && <p className="error">{error} 연결되면 통계를 보여 드릴게요.</p>}
      {!current && loading && <p className="muted">불러오는 중…</p>}

      {stats && stats.tastings === 0 && (
        <p className="empty">
          {period === "all" ? "아직 와인 기록이 없어요." : `${PERIOD_LABELS[period]} 동안의 기록이 없어요.`}
          <br />
          기록이 쌓이면 여기에서 내 취향을 볼 수 있어요.
        </p>
      )}

      {stats && stats.tastings > 0 && <StatsBody stats={stats} />}

      {stats && (stats.no_wine > 0 || pending > 0) && (
        <p className="muted small-text">
          {stats.no_wine > 0 && `와인 정보가 없는 기록 ${stats.no_wine}개는 빼고 셌어요. `}
          {pending > 0 && `아직 맥미니에 올라가지 않은 변경 ${pending}개는 들어 있지 않아요.`}
        </p>
      )}
    </main>
  );
}

function StatsBody({ stats }: { stats: Stats }) {
  const since = stats.since;
  const yesRate = stats.repurchase_answered ? Math.round((stats.repurchase_yes / stats.repurchase_answered) * 100) : null;
  const monthTitle = stats.period === "all" ? "달마다 마신 병수 (최근 12개월)" : "달마다 마신 병수";
  const bands = stats.price_bands.filter((b) => b.count > 0);

  return (
    <>
      <div className="stat-tiles">
        <div className="stat-tile">
          <span className="stat-label">마신 병수</span>
          <span className="stat-value">{stats.tastings}병</span>
          <span className="stat-sub">와인 {stats.wines}가지</span>
        </div>
        <div className="stat-tile">
          <span className="stat-label">평균 별점</span>
          <span className="stat-value">{stats.avg_rating === null ? "–" : stats.avg_rating.toFixed(1)}</span>
          <span className="stat-sub">별점 {stats.rated}개</span>
        </div>
        <div className="stat-tile">
          <span className="stat-label">또 살래요</span>
          <span className="stat-value">{yesRate === null ? "–" : `${yesRate}%`}</span>
          <span className="stat-sub">{stats.repurchase_answered ? `${stats.repurchase_answered}개 중 ${stats.repurchase_yes}개` : "답한 기록 없음"}</span>
        </div>
      </div>

      <section className="card">
        <MonthChart months={stats.months} title={monthTitle} />
      </section>

      <section className="card">
        <h2>많이 마신 와인</h2>
        <GroupBars title="종류" items={stats.types} kind="type" since={since} />
        <GroupBars title="국가" items={stats.countries} kind="country" since={since} />
        <GroupBars title="품종" items={stats.grapes} kind="grape" since={since} note="블렌드는 품종마다 셌어요" />
      </section>

      <section className="card">
        <h2>평균 맛</h2>
        {stats.taste.count === 0 ? (
          <p className="muted">맛 수치가 있는 기록이 아직 없어요. 맛 메모를 쓰면 AI가 수치로 정리해요.</p>
        ) : (
          <>
            <TasteBars values={roundedTaste(stats.taste)} />
            <p className="muted small-text">맛 수치가 있는 기록 {stats.taste.count}개의 평균</p>
          </>
        )}
      </section>

      <section className="card">
        <h2>가격대별 별점</h2>
        {bands.length === 0 ? (
          <p className="muted">가격대를 적은 기록이 아직 없어요. 기록에서 가격대를 고르거나 셀러에 병당 가격을 넣어 보세요.</p>
        ) : (
          <ul className="hbars" aria-label="가격대별 평균 별점">
            {bands.map((b) => (
              <li key={b.band}>
                <Link className="hbar" to={searchLink("price_band", b.band, since)}>
                  <span className="hbar-label">{PRICE_BAND_LABELS[b.band]}</span>
                  <span className="hbar-track">
                    {b.avg_rating !== null && <span className="hbar-fill" style={{ width: `${(b.avg_rating / 5) * 100}%` }} />}
                  </span>
                  <span className="hbar-value">
                    {b.avg_rating === null ? "별점 없음" : `★ ${b.avg_rating.toFixed(1)}`} · {b.count}병
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {bands.length > 0 && stats.price_unknown > 0 && <p className="muted small-text">가격을 모르는 기록 {stats.price_unknown}개는 빼고 셌어요.</p>}
      </section>

      <ValueCard stats={stats} />
    </>
  );
}

function GroupBars({ title, items, kind, since, note }: {
  title: string;
  items: StatGroup[];
  kind: "type" | "country" | "grape";
  since: string | null;
  note?: string;
}) {
  if (items.length === 0) return null;
  const max = Math.max(...items.map((g) => g.count));
  return (
    <div className="hbar-group">
      <h3>{title}</h3>
      <ul className="hbars" aria-label={`많이 마신 ${title}`}>
        {items.map((g) => (
          <li key={g.key}>
            <Link className="hbar" to={searchLink(kind, g.key, since)}>
              <span className="hbar-label">{g.label}</span>
              <span className="hbar-track">
                <span className="hbar-fill" style={{ width: `${(g.count / max) * 100}%` }} />
              </span>
              <span className="hbar-value">
                {g.count}병{g.avg_rating !== null && ` · ★ ${g.avg_rating.toFixed(1)}`}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {note && <p className="muted small-text">{note}</p>}
    </div>
  );
}

function ValueCard({ stats }: { stats: Stats }) {
  const [minRating, setMinRating] = useState(4);
  const { items, unpriced } = valueRanking(stats.value, minRating);
  return (
    <section className="card">
      <div className="card-head">
        <h2>가성비 좋은 와인</h2>
      </div>
      <div className="chips" role="group" aria-label="기준 별점">
        {VALUE_MIN_RATINGS.map((r) => (
          <button key={r} type="button" className={minRating === r ? "selected" : undefined} aria-pressed={minRating === r} onClick={() => setMinRating(r)}>
            ★ {r.toFixed(1)} 이상
          </button>
        ))}
      </div>
      <p className="muted small-text">평균 별점 {minRating.toFixed(1)}점 이상인 와인을 병당 가격이 싼 순서로 보여 줘요.</p>
      {items.length === 0 ? (
        <p className="muted">아직 해당하는 와인이 없어요.</p>
      ) : (
        <ol className="value-list">
          {items.map((v, i) => (
            <li key={v.wine.id}>
              <Link to={`/w/${v.wine.id}`} className="value-row">
                <span className="value-rank">{i + 1}</span>
                <span className="value-name">
                  <b>{wineTitle(v.wine)}</b>
                  <small className="muted">
                    {/* 좁은 화면에서 잘려도 별점은 보이게 앞에 둔다 */}
                    {[`★ ${v.avg_rating.toFixed(1)}`, v.count > 1 ? `${v.count}번` : null, wineSubtitle(v.wine)].filter(Boolean).join(" · ")}
                  </small>
                </span>
                <span className="value-price">
                  {priceText(v)}
                  {v.price_source === "band" && <small className="muted">기록한 가격대</small>}
                  {v.price_source === "cellar" && <small className="muted">셀러 병당</small>}
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}
      {unpriced > 0 && (
        <p className="muted small-text">
          가격을 모르는 와인 {unpriced}개는 빠졌어요. 기록에 가격대를 고르거나 셀러에 병당 가격을 넣으면 들어가요.
        </p>
      )}
    </section>
  );
}
