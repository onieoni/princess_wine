import { useEffect, useState } from "react";
import { errorMessage, exportUrl, getExportInfo, type ExportInfo } from "../api";
import { canShareFile, downloadZip, formatMb } from "../lib/exportFile";

type Ready = { file: File; url: string; photos: boolean };

/** 상태 화면: 기록·와인·셀러를 CSV(+사진) zip으로 내 폰에 저장 (3단계 M15). */
export default function ExportCard() {
  const [info, setInfo] = useState<ExportInfo | null>(null);
  const [busy, setBusy] = useState<{ photos: boolean; received: number; total: number | null } | null>(null);
  const [ready, setReady] = useState<Ready | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    getExportInfo().then(setInfo, () => setInfo(null));
  }, []);

  useEffect(() => () => {
    if (ready) URL.revokeObjectURL(ready.url);
  }, [ready]);

  async function prepare(photos: boolean) {
    setError(null);
    setSaved(false);
    setReady(null);
    setBusy({ photos, received: 0, total: null });
    try {
      const file = await downloadZip(exportUrl(photos), (received, total) => setBusy({ photos, received, total }));
      setReady({ file, url: URL.createObjectURL(file), photos });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function share() {
    if (!ready) return;
    try {
      await navigator.share({ files: [ready.file], title: ready.file.name });
      setSaved(true);
    } catch (err) {
      if ((err as { name?: string }).name !== "AbortError") setError(errorMessage(err));
    }
  }

  return (
    <section className="card">
      <h2>내보내기</h2>
      <p className="muted small-text">
        기록·와인·셀러를 표(CSV)로, 원하면 사진까지 zip 파일 하나로 받아요. 엑셀·넘버스에서 바로 열려요.
      </p>
      {info && (
        <p className="small-text">
          기록 {info.tastings}개 · 와인 {info.wines}가지 · 셀러 {info.cellar}개 · 사진 {info.photos}장
          {info.photos > 0 && ` (${formatMb(info.photo_bytes)})`}
        </p>
      )}

      {!ready && (
        <div className="export-buttons">
          <button type="button" className="secondary" disabled={busy !== null} onClick={() => void prepare(false)}>
            {busy && !busy.photos ? "만드는 중…" : "표만 (CSV)"}
          </button>
          <button type="button" className="secondary" disabled={busy !== null} onClick={() => void prepare(true)}>
            {busy?.photos
              ? busy.received > 0
                ? `받는 중… ${formatMb(busy.received)}${busy.total ? ` / ${formatMb(busy.total)}` : ""}`
                : "만드는 중…"
              : "표 + 사진 (zip)"}
          </button>
        </div>
      )}

      {ready && (
        <div className="export-ready">
          <p>
            ✅ <b>{ready.file.name}</b> ({formatMb(ready.file.size)}) 준비됐어요.
          </p>
          {canShareFile(ready.file) ? (
            <button type="button" className="primary" onClick={() => void share()}>
              저장하기 (파일 앱 등)
            </button>
          ) : (
            <a className="button-link primary" href={ready.url} download={ready.file.name}>
              내려받기
            </a>
          )}
          {saved && <p className="muted small-text">저장했어요. '파일' 앱에서 zip을 누르면 풀려요.</p>}
          <button type="button" className="text-button" onClick={() => setReady(null)}>
            다른 것 받기
          </button>
        </div>
      )}

      {error && <p className="error">{error}</p>}
      <p className="muted small-text">
        아이폰 홈 화면 앱에서 저장이 안 되면 Safari에서 앱 주소를 열어 같은 곳(분석 › ⚙︎)에서 받아 보세요.
      </p>
    </section>
  );
}
