import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { Link } from "react-router";
import { formatDate, formatShortDate } from "../api";
import { RATING_MAX, RATING_MIN, nearestPoint, ratingPoints, type RatingPoint } from "../lib/calendar";
import { useElementWidth } from "../lib/hooks";

const HEIGHT = 168;
const PAD = { left: 30, right: 30, top: 16, bottom: 28 };
const TICKS = [1, 2, 3, 4, 5];
const TITLE_OFFSET = 24; // 그래프 위 제목('점수 변화') 높이

type Item = { id: string; tasted_at: string; rating: number | null };

/**
 * 평점 변화 그래프 (같은 와인을 두 번 이상 별점 매겼을 때).
 * 선 하나라 범례 없이 제목으로 이름을 대신한다. 값마다 숫자를 달지 않고 마지막 점만 표시하고,
 * 나머지는 누르면(마우스를 올리면) 나오는 말풍선과 아래 시음 기록 목록에서 본다.
 */
export default function RatingChart({ tastings }: { tastings: Item[] }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(boxRef);
  const points = useMemo(
    () => ratingPoints(tastings, { left: PAD.left, right: width - PAD.right, top: PAD.top, bottom: HEIGHT - PAD.bottom }),
    [tastings, width],
  );
  const [active, setActive] = useState<RatingPoint | null>(null);

  if (points.length < 2) return null; // 부르는 쪽에서 별점 있는 기록이 2개 이상일 때만 그린다

  const y = (r: number) => HEIGHT - PAD.bottom - ((r - RATING_MIN) / (RATING_MAX - RATING_MIN)) * (HEIGHT - PAD.top - PAD.bottom);
  const path = points.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join("");
  const last = points[points.length - 1];
  const summary = points.map((p) => `${formatShortDate(new Date(p.time).toISOString())} ${p.rating.toFixed(1)}점`).join(", ");

  function onPointer(e: PointerEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    setActive(nearestPoint(points, e.clientX - rect.left));
  }

  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = active ? points.findIndex((p) => p.id === active.id) : points.length;
    const next = Math.min(points.length - 1, Math.max(0, i + (e.key === "ArrowRight" ? 1 : -1)));
    setActive(points[next]);
  }

  return (
    <div className="rating-chart" ref={boxRef}>
      <h3>점수 변화</h3>
      <svg
        width={width}
        height={HEIGHT}
        viewBox={`0 0 ${width} ${HEIGHT}`}
        role="img"
        aria-label={`점수 변화: ${summary}`}
        tabIndex={0}
        onPointerMove={onPointer}
        onPointerDown={onPointer}
        onPointerLeave={(e) => e.pointerType === "mouse" && setActive(null)}
        onKeyDown={onKey}
        onFocus={() => setActive((a) => a ?? last)}
        onBlur={() => setActive(null)}
      >
        {TICKS.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} />
            <text className="chart-tick" x={PAD.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {t}
            </text>
          </g>
        ))}
        <text className="chart-tick" x={points[0].x} y={HEIGHT - 8} textAnchor="start">
          {formatShortDate(new Date(points[0].time).toISOString())}
        </text>
        <text className="chart-tick" x={last.x} y={HEIGHT - 8} textAnchor="end">
          {formatShortDate(new Date(last.time).toISOString())}
        </text>
        {active && <line className="chart-crosshair" x1={active.x} x2={active.x} y1={PAD.top} y2={HEIGHT - PAD.bottom} />}
        <path className="chart-line" d={path} />
        {points.map((p) => (
          <circle key={p.id} className={`chart-dot${active?.id === p.id ? " active" : ""}`} cx={p.x} cy={p.y} r={4} />
        ))}
        {/* 마지막 점에만 숫자 (나머지는 말풍선·목록) */}
        <text className="chart-value" x={last.x} y={last.y - 12} textAnchor="end">
          {last.rating.toFixed(1)}
        </text>
      </svg>
      {active && (
        <div
          className="chart-tooltip"
          // 점을 가리지 않게 옆에 둔다: 왼쪽 절반의 점이면 오른쪽에, 오른쪽 절반이면 왼쪽에
          style={{
            top: TITLE_OFFSET + Math.min(Math.max(active.y - 30, 0), HEIGHT - PAD.bottom - 64),
            ...(active.x < width / 2 ? { left: active.x + 14 } : { right: width - active.x + 14 }),
          }}
          role="status"
        >
          <strong>{active.rating.toFixed(1)}점</strong>
          <span>{formatDate(new Date(active.time).toISOString())}</span>
          <Link to={`/t/${active.id}`}>기록 보기 ›</Link>
        </div>
      )}
    </div>
  );
}
