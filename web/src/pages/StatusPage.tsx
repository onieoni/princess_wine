import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { errorMessage, getAiUsage, getHealth, type AiUsage, type Health } from "../api";
import ExportCard from "../components/ExportCard";
import EnvCard from "../EnvCard";
import { db, type OutboxEntry } from "../lib/db";
import { useSyncState } from "../lib/hooks";
import { discardFailed, retryFailed, syncNow } from "../lib/sync";

const OP_LABELS: Record<OutboxEntry["op"], string> = {
  tasting: "기록 저장",
  photo: "사진",
  "wine-put": "와인 입력",
  "wine-patch": "와인 수정",
  delete: "기록 삭제",
  structure: "다시 정리",
  retry: "다시 시도",
  "cellar-put": "셀러 저장",
  "cellar-delete": "셀러 삭제",
};

function formatDateTime(ms: number): string {
  return new Date(ms).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" });
}

const DAY_MS = 24 * 60 * 60 * 1000;

/** 맥미니가 매일 새벽 3시에 iCloud Drive로 하는 백업의 마지막 결과 */
function BackupCard({ backup }: { backup: NonNullable<Health["backup"]> | null }) {
  const lastOk = backup?.last_ok_at ? Date.parse(backup.last_ok_at) : null;
  const stale = lastOk !== null && Date.now() - lastOk > 2 * DAY_MS;
  return (
    <section className="card">
      <h2>백업</h2>
      {!backup ? (
        <p className="muted">아직 백업한 적이 없어요. 맥미니가 매일 새벽 3시에 백업해요.</p>
      ) : (
        <>
          <dl className="facts">
            <dt>마지막 백업</dt>
            <dd>{lastOk !== null ? formatDateTime(lastOk) : "성공한 적 없음"}</dd>
            <dt>위치</dt>
            <dd>{backup.location ?? "–"}</dd>
            <dt>보관</dt>
            <dd>DB 스냅샷 {backup.snapshots}개 (30일)</dd>
          </dl>
          {!backup.ok && <p className="error">마지막 백업이 실패했어요. {backup.message}</p>}
          {backup.ok && stale && <p className="error">이틀 넘게 백업이 안 됐어요. 맥미니가 켜져 있는지 확인해 주세요.</p>}
          {backup.ok && !stale && backup.message && <p className="muted small-text">{backup.message}</p>}
        </>
      )}
    </section>
  );
}

/** 폰에 쌓인 변경과 연결 상태. 서버가 거절한 것은 다시 보내거나 버릴 수 있다. */
function SyncCard() {
  const sync = useSyncState();
  const entries = useLiveQuery(() => db.outbox.orderBy("seq").toArray(), []) ?? [];
  const photos = useLiveQuery(() => db.photos.toArray(), []) ?? [];
  const [persisted, setPersisted] = useState<boolean | null>(null);

  useEffect(() => {
    navigator.storage?.persisted?.().then(setPersisted, () => setPersisted(null));
  }, []);

  const queued = entries.filter((e) => !e.failed);
  const failed = entries.filter((e) => e.failed);
  const photoMb = photos.reduce((sum, p) => sum + p.blob.size, 0) / 1024 / 1024;

  return (
    <section className="card">
      <h2>동기화</h2>
      <dl className="facts">
        <dt>연결</dt>
        <dd>{sync.reachable === null ? "확인 중…" : sync.reachable ? "맥미니와 연결됨" : "연결 안 됨 (폰에 저장 중)"}</dd>
        <dt>올릴 것</dt>
        <dd>
          {queued.length}개
          {photos.length > 0 && ` · 사진 ${photos.length}장 (${photoMb.toFixed(1)}MB)`}
        </dd>
        <dt>마지막 동기화</dt>
        <dd>{sync.lastSyncAt ? formatDateTime(sync.lastSyncAt) : "아직 없음"}</dd>
        {persisted !== null && (
          <>
            <dt>폰 저장소</dt>
            <dd>{persisted ? "지워지지 않게 보호됨" : "공간이 부족하면 지워질 수 있음"}</dd>
          </>
        )}
      </dl>
      {sync.reachable === false && sync.lastError && <p className="muted small-text">{sync.lastError}</p>}
      <button type="button" className="secondary" disabled={sync.syncing} onClick={() => void syncNow({ resetBackoff: true })}>
        {sync.syncing ? "보내는 중…" : "지금 보내기"}
      </button>

      {failed.length > 0 && (
        <div className="failed-list">
          <p className="error">서버가 받지 않은 변경 {failed.length}개</p>
          {failed.map((e) => (
            <div key={e.seq} className="failed-item">
              <span>
                <b>{OP_LABELS[e.op]}</b>
                <br />
                <small className="muted">{e.failed}</small>
              </span>
              <span className="failed-actions">
                <button type="button" className="text-button" onClick={() => void retryFailed(e.seq!)}>
                  다시 보내기
                </button>
                <button
                  type="button"
                  className="text-button danger-text"
                  onClick={() => {
                    if (window.confirm("이 변경을 버릴까요? 폰에서 지워지고 되돌릴 수 없어요.")) void discardFailed(e.seq!);
                  }}
                >
                  버리기
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

const KIND_LABELS: Record<string, string> = {
  label: "라벨 인식",
  structure: "맛 정리",
  transcribe: "받아쓰기",
  lookup: "찾아보기",
  import: "주문내역",
  insight: "취향 분석",
};
const USD_TO_KRW = 1400;

export default function StatusPage() {
  const navigate = useNavigate();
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
        <button
          type="button"
          className="back text-button"
          onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/stats"))}
        >
          ‹ 뒤로
        </button>
        <span className="muted">상태 · 동기화 · 백업</span>
      </header>

      <SyncCard />
      {health && <BackupCard backup={health.backup ?? null} />}
      <ExportCard />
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
