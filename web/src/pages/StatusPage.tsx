import { useEffect, useState } from "react";
import { Link } from "react-router";
import { errorMessage, getAiUsage, getHealth, type AiUsage, type Health } from "../api";
import EnvCard from "../EnvCard";

const KIND_LABELS: Record<string, string> = { label: "라벨 인식", structure: "맛 정리", transcribe: "받아쓰기" };
const USD_TO_KRW = 1400;

export default function StatusPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [usage, setUsage] = useState<AiUsage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getHealth().then(setHealth).catch((err: unknown) => setError(errorMessage(err)));
    getAiUsage(30).then(setUsage).catch((err: unknown) => setError(errorMessage(err)));
  }, []);

  return (
    <main className="app">
      <header className="top">
        <Link to="/" className="back">
          ‹ 목록
        </Link>
        <span className="muted">상태</span>
      </header>

      <EnvCard />

      {error && <p className="error">{error}</p>}

      {health && (
        <section className="card">
          <h2>서버</h2>
          <dl className="facts">
            <dt>버전</dt>
            <dd>{health.version}</dd>
            <dt>AI</dt>
            <dd>{health.ai_model ?? health.ai_provider ?? "–"}</dd>
            <dt>받아쓰기</dt>
            <dd>{health.transcriber_model ?? health.transcriber ?? "–"}</dd>
            <dt>대기 중 작업</dt>
            <dd>{(health.jobs?.queued ?? 0) + (health.jobs?.running ?? 0)}개</dd>
            {(health.jobs?.failed ?? 0) > 0 && (
              <>
                <dt>실패한 작업</dt>
                <dd>{health.jobs?.failed}개</dd>
              </>
            )}
          </dl>
          {health.ai_problems && health.ai_problems.length > 0 && <p className="error">{health.ai_problems.join(" / ")}</p>}
        </section>
      )}

      {usage && (
        <section className="card">
          <h2>AI 사용량 (최근 {usage.days}일)</h2>
          {usage.items.length === 0 ? (
            <p className="muted">아직 사용 기록이 없어요.</p>
          ) : (
            <table className="result">
              <thead>
                <tr>
                  <th>작업</th>
                  <th>횟수</th>
                  <th>평균</th>
                  <th>예상 비용</th>
                </tr>
              </thead>
              <tbody>
                {usage.items.map((item) => (
                  <tr key={`${item.kind}-${item.model}`}>
                    <td>
                      {KIND_LABELS[item.kind] ?? item.kind}
                      <br />
                      <small className="muted">{item.model}</small>
                    </td>
                    <td>
                      {item.calls}
                      {item.failed > 0 && <small className="muted"> (실패 {item.failed})</small>}
                    </td>
                    <td>{item.avg_seconds}초</td>
                    <td>{item.est_usd !== null ? `약 ${Math.round(item.est_usd * USD_TO_KRW)}원` : item.provider === "openai" ? "–" : "무료"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {usage.total_est_usd !== null && (
            <p className="muted">
              합계 약 {Math.round(usage.total_est_usd * USD_TO_KRW)}원 (${usage.total_est_usd.toFixed(4)}, 1달러 {USD_TO_KRW}원 기준)
            </p>
          )}
        </section>
      )}
    </main>
  );
}
