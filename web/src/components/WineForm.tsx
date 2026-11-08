import { useState, type FormEvent } from "react";
import { WINE_TYPE_LABELS, errorMessage, type Wine, type WinePatch, type WineType } from "../api";

/** 와인 정보 입력·수정 폼 (기록 화면, 와인 상세 화면) */
export default function WineForm({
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
