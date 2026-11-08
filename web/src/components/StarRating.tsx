import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

type Props = {
  value: number | null;
  onChange?: (value: number) => void;
  size?: "sm" | "lg";
};

const STARS = [1, 2, 3, 4, 5];

function fillPercent(value: number | null, star: number): number {
  if (value === null) return 0;
  if (value >= star) return 100;
  if (value >= star - 0.5) return 50;
  return 0;
}

/** 별점 0.5~5.0. onChange가 있으면 탭·드래그·화살표 키로 고칠 수 있다. */
export default function StarRating({ value, onChange, size = "lg" }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [preview, setPreview] = useState<number | null>(null);
  const editable = Boolean(onChange);
  const shown = preview ?? value;

  function valueAt(clientX: number): number {
    const rect = ref.current!.getBoundingClientRect();
    const ratio = (clientX - rect.left) / rect.width;
    return Math.min(5, Math.max(0.5, Math.ceil(ratio * 10) / 2));
  }

  function onPointerDown(e: PointerEvent<HTMLDivElement>) {
    if (!editable) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setPreview(valueAt(e.clientX));
  }

  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    if (preview !== null) setPreview(valueAt(e.clientX));
  }

  function onPointerUp(e: PointerEvent<HTMLDivElement>) {
    if (preview === null) return;
    const next = valueAt(e.clientX);
    setPreview(null);
    if (next !== value) onChange?.(next);
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (!editable) return;
    const delta = e.key === "ArrowRight" || e.key === "ArrowUp" ? 0.5 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -0.5 : 0;
    if (!delta) return;
    e.preventDefault();
    onChange?.(Math.min(5, Math.max(0.5, (value ?? 0) + delta)));
  }

  return (
    <div className={`stars stars-${size}${editable ? " editable" : ""}`}>
      <div
        ref={ref}
        className="stars-row"
        role={editable ? "slider" : "img"}
        aria-label={editable ? "별점" : `별점 ${value ?? "없음"}`}
        aria-valuemin={editable ? 0.5 : undefined}
        aria-valuemax={editable ? 5 : undefined}
        aria-valuenow={editable ? (value ?? undefined) : undefined}
        tabIndex={editable ? 0 : undefined}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => setPreview(null)}
        onKeyDown={onKeyDown}
      >
        {STARS.map((star) => (
          <span key={star} className="star" aria-hidden="true">
            ★<span className="star-fill" style={{ width: `${fillPercent(shown, star)}%` }}>★</span>
          </span>
        ))}
      </div>
      {size === "lg" && <span className="stars-value">{shown !== null ? shown.toFixed(1) : "–"}</span>}
    </div>
  );
}
