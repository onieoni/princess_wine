import { useEffect, useState } from "react";
import { errorMessage, getInsights, runInsight, type Insight, type InsightsPage } from "../api";
import { insightState, loadSavedInsights, saveInsights, withNewInsight } from "../lib/insights";

function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString("ko-KR", { year: "numeric", month: "long", day: "numeric" });
}

/** 분석 탭 맨 위: AI가 정리한 내 취향과 다음에 살 와인 (3단계 M14). 기간과 상관없이 모든 기록으로 분석한다. */
export default function InsightCard() {
  const [page, setPage] = useState<InsightsPage | null>(null);
  const [savedAt, setSavedAt] = useState<number | null>(null); // 보관해 둔 목록을 보여 줄 때 그 시각
  const [loadError, setLoadError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let fresh = false;
    void loadSavedInsights().then((saved) => {
      if (alive && saved && !fresh) {
        setPage(saved.page);
        setSavedAt(saved.savedAt);
      }
    });
    getInsights()
      .then((next) => {
        if (!alive) return;
        fresh = true;
        setPage(next);
        setSavedAt(null);
        void saveInsights(next);
      })
      .catch((err: unknown) => alive && setLoadError(errorMessage(err)));
    return () => {
      alive = false;
    };
  }, []);

  async function analyze() {
    if (!page) return;
    setRunning(true);
    setRunError(null);
    try {
      const next = withNewInsight(page, await runInsight());
      setPage(next);
      setSavedAt(null);
      void saveInsights(next);
    } catch (err) {
      setRunError(errorMessage(err));
    } finally {
      setRunning(false);
    }
  }

  const latest = page?.items[0] ?? null;
  const older = page?.items.slice(1) ?? [];
  const state = page ? insightState(page) : null;
  const offline = savedAt !== null && loadError !== null;

  return (
    <section className="card insight-card">
      <div className="card-head">
        <h2>내 취향</h2>
        {latest && (
          <span className="muted small-text">
            {formatDay(latest.generated_at)} · 기록 {latest.based_on_count}개
          </span>
        )}
      </div>

      {!page && !loadError && <p className="muted">불러오는 중…</p>}
      {!page && loadError && <p className="error">{loadError}</p>}
      {offline && <p className="muted small-text">맥미니에 연결되지 않아 폰에 보관한 분석을 보여 드려요.</p>}

      {latest ? (
        <InsightBody insight={latest} />
      ) : (
        page && (
          <p className="muted">
            AI가 지금까지의 기록(별점·맛·향·재구매 의향·가격대)을 보고 내 취향을 정리하고, 다음에 사 볼 와인을 추천해요. 메모 원문은 보내지 않아요.
          </p>
        )
      )}

      {page && state === "need_more" && (
        <p className="muted small-text">
          별점 있는 기록이 {page.min_rated}개 이상이면 분석할 수 있어요 (지금 {page.rated}개).
        </p>
      )}
      {page && state !== "need_more" && !offline && (
        <div className="insight-actions">
          {state === "stale" && <p className="muted small-text">마지막 분석 뒤에 새로 쓰거나 고친 기록이 {page.new_since}개 있어요.</p>}
          <button
            type="button"
            className={state === "fresh" ? "secondary" : "primary"}
            disabled={running}
            onClick={() => void analyze()}
          >
            {running ? "분석하는 중… (20초쯤 걸려요)" : latest ? "다시 분석하기" : "취향 분석하기"}
          </button>
          <p className="muted small-text">기록 {page.tastings}개로 분석해요. AI 사용료는 한 번에 10원 안쪽이에요.</p>
        </div>
      )}
      {runError && <p className="error">{runError}</p>}

      {older.length > 0 && (
        <details className="insight-history">
          <summary>지난 분석 {older.length}개 — 취향이 어떻게 바뀌었는지 보기</summary>
          {older.map((insight) => (
            <details key={insight.id} className="insight-old">
              <summary>
                {formatDay(insight.generated_at)} · 기록 {insight.based_on_count}개
              </summary>
              <InsightBody insight={insight} />
            </details>
          ))}
        </details>
      )}
    </section>
  );
}

function InsightBody({ insight }: { insight: Insight }) {
  const { summary, likes, dislikes, recommendations, note } = insight.content;
  return (
    <div className="insight-body">
      <p className="insight-summary">{summary}</p>
      {likes.length > 0 && (
        <div className="insight-points">
          <h3>좋아하는 것</h3>
          <ul>
            {likes.map((item, i) => (
              <li key={i}>👍 {item}</li>
            ))}
          </ul>
        </div>
      )}
      {dislikes.length > 0 && (
        <div className="insight-points">
          <h3>덜 좋아하는 것</h3>
          <ul>
            {dislikes.map((item, i) => (
              <li key={i}>👎 {item}</li>
            ))}
          </ul>
        </div>
      )}
      {recommendations.length > 0 && (
        <div className="insight-points">
          <h3>다음에 사 볼 와인</h3>
          <ol className="reco-list">
            {recommendations.map((r, i) => (
              <li key={i}>
                <div className="reco-head">
                  <b>{r.title}</b>
                  {r.price_hint && <span className="reco-price">{r.price_hint}</span>}
                </div>
                <p>{r.why}</p>
                {r.examples.length > 0 && <p className="muted small-text">예: {r.examples.join(" · ")}</p>}
              </li>
            ))}
          </ol>
        </div>
      )}
      {note && <p className="muted small-text">ⓘ {note}</p>}
    </div>
  );
}
