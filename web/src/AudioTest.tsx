import { useEffect, useRef, useState } from "react";
import { errorMessage, formatBytes, testUpload, type UploadResult } from "./api";
import ResultTable from "./ResultTable";

const MAX_SECONDS = 60;
// 아이폰은 mp4(AAC), 안드로이드 Chrome은 webm(Opus)을 주로 지원한다
const MIME_CANDIDATES = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"];

function pickMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  return MIME_CANDIDATES.find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
}

function extensionFor(mime: string): string {
  if (mime.includes("mp4")) return "m4a";
  if (mime.includes("webm")) return "webm";
  if (mime.includes("ogg")) return "ogg";
  return "bin";
}

type Recording = { blob: Blob; url: string; seconds: number; mime: string };

export default function AudioTest() {
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [clip, setClip] = useState<Recording | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const tickRef = useRef<number | null>(null);
  const limitRef = useRef<number | null>(null);

  function clearTimers() {
    if (tickRef.current !== null) window.clearInterval(tickRef.current);
    if (limitRef.current !== null) window.clearTimeout(limitRef.current);
    tickRef.current = null;
    limitRef.current = null;
  }

  useEffect(
    () => () => {
      clearTimers();
      recorderRef.current?.stream.getTracks().forEach((t) => t.stop());
    },
    [],
  );

  useEffect(() => () => {
    if (clip) URL.revokeObjectURL(clip.url);
  }, [clip]);

  function stop() {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }

  async function start() {
    setError(null);
    setResult(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("이 브라우저는 녹음을 지원하지 않습니다");
      return;
    }

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      setError(`마이크를 쓸 수 없습니다 (${err instanceof Error ? err.name : String(err)})`);
      return;
    }

    const mime = pickMimeType();
    const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks: Blob[] = [];
    const startedAt = performance.now();
    const secondsSinceStart = () => Math.round((performance.now() - startedAt) / 100) / 10;

    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data);
    };
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      clearTimers();
      const type = recorder.mimeType || mime || "audio/webm";
      const blob = new Blob(chunks, { type });
      setClip({ blob, url: URL.createObjectURL(blob), seconds: secondsSinceStart(), mime: type });
      setRecording(false);
    };

    recorderRef.current = recorder;
    recorder.start();
    setRecording(true);
    setElapsed(0);
    tickRef.current = window.setInterval(() => setElapsed(secondsSinceStart()), 100);
    limitRef.current = window.setTimeout(stop, MAX_SECONDS * 1000);
  }

  async function upload() {
    if (!clip) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await testUpload("audio", clip.blob, `recording.${extensionFor(clip.mime)}`));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>② 마이크 테스트</h2>
      <p className="muted">와인 맛을 말한다고 생각하고 최대 {MAX_SECONDS}초 동안 말해 보세요.</p>
      {recording ? (
        <button type="button" className="danger" onClick={stop}>
          ⏹ 녹음 끝내기 ({elapsed.toFixed(1)}초)
        </button>
      ) : (
        <button type="button" className="primary" onClick={start}>
          🎤 녹음 시작
        </button>
      )}
      {clip && !recording && (
        <>
          <audio className="player" controls src={clip.url} />
          <p className="muted">
            폰에서 본 녹음: {clip.mime} · {clip.seconds}초 · {formatBytes(clip.blob.size)}
          </p>
          <button type="button" className="primary" disabled={busy} onClick={upload}>
            {busy ? "보내는 중…" : "맥미니로 보내기"}
          </button>
        </>
      )}
      {error && <p className="error">{error}</p>}
      {result && <ResultTable result={result} />}
    </section>
  );
}
