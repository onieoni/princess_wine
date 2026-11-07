import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { errorMessage, formatBytes, testUpload, type UploadResult } from "./api";
import ResultTable from "./ResultTable";

export default function PhotoTest() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => () => {
    if (preview) URL.revokeObjectURL(preview);
  }, [preview]);

  function onPick(e: ChangeEvent<HTMLInputElement>) {
    const picked = e.target.files?.[0];
    e.target.value = "";
    if (!picked) return;
    setFile(picked);
    setPreview(URL.createObjectURL(picked));
    setResult(null);
    setError(null);
  }

  async function onUpload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await testUpload("photo", file, file.name || "photo.jpg"));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>① 카메라 테스트</h2>
      <p className="muted">와인 라벨을 찍는다고 생각하고 아무거나 찍어 보세요.</p>
      <input ref={inputRef} type="file" accept="image/*" capture="environment" hidden onChange={onPick} />
      <button type="button" className="primary" onClick={() => inputRef.current?.click()}>
        📷 사진 찍기
      </button>
      {file && preview && (
        <>
          <img className="preview" src={preview} alt="찍은 사진 미리보기" />
          <p className="muted">
            폰에서 본 파일: {file.type || "형식 모름"} · {formatBytes(file.size)}
          </p>
          <button type="button" className="primary" disabled={busy} onClick={onUpload}>
            {busy ? "보내는 중…" : "맥미니로 보내기"}
          </button>
        </>
      )}
      {error && <p className="error">실패: {error}</p>}
      {result && <ResultTable result={result} />}
    </section>
  );
}
