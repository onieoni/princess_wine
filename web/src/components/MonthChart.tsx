import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { StatMonth } from "../api";
import { useElementWidth } from "../lib/hooks";
import { barLayout, barPath, countTicks, monthLabel, monthLongLabel } from "../lib/stats";

const HEIGHT = 160;
const PAD = { left: 28, right: 8, top: 20, bottom: 24 };
const TITLE_OFFSET = 24; // 그래프 위 제목 높이

/**
 * 월별 기록 수 (세로 막대 하나의 묶음이라 범례 없이 제목으로 이름을 대신한다).
 * 숫자는 이번 달 막대에만 달고, 나머지는 누르면(마우스를 올리면) 나오는 말풍선과 '표로 보기'에서 본다.
 */
export default function MonthChart({ months, title }: { months: StatMonth[]; title: string }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(boxRef);
  const ticks = useMemo(() => countTicks(Math.max(0, ...months.map((m) => m.count))), [months]);
  const top = ticks[ticks.length - 1];
  const box = useMemo(() => ({ left: PAD.left, right: width - PAD.right, top: PAD.top, bottom: HEIGHT - PAD.bottom }), [width]);
  const bars = useMemo(() => barLayout(months.map((m) => m.count), box, top), [months, box, top]);
  const [active, setActive] = useState<number | null>(null);

  if (months.length === 0) return null;
  const y = (v: number) => box.bottom - (v / top) * (box.bottom - box.top);
  const last = bars.length - 1;
  // 칸이 좁으면 달 이름을 하나 걸러 (이번 달은 항상)
  const showLabel = (i: number) => bars[0].band >= 26 || (last - i) % 2 === 0;
  const summary = months.map((m) => `${monthLongLabel(m.month)} ${m.count}병`).join(", ");
  const current = active === null ? null : months[active];
  const geom = active === null ? null : bars[active];

  function onPointer(e: PointerEvent<SVGSVGElement>) {
    const x = e.clientX - e.currentTarget.getBoundingClientRect().left;
    const i = Math.floor((x - box.left) / bars[0].band);
    setActive(i >= 0 && i < bars.length ? i : null);
  }

  function onKey(e: KeyboardEvent<SVGSVGElement>) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = active ?? bars.length;
    setActive(Math.min(last, Math.max(0, i + (e.key === "ArrowRight" ? 1 : -1))));
  }

  return (
    <div className="month-chart" ref={boxRef}>
      <h3>{title}</h3>
      <svg
        width={width}
        height={HEIGHT}
        viewBox={`0 0 ${width} ${HEIGHT}`}
        role="img"
        aria-label={`${title}: ${summary}`}
        tabIndex={0}
        onPointerMove={onPointer}
        onPointerDown={onPointer}
        onPointerLeave={(e) => e.pointerType === "mouse" && setActive(null)}
        onKeyDown={onKey}
        onFocus={() => setActive((a) => a ?? last)}
        onBlur={() => setActive(null)}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={box.left} x2={box.right} y1={y(t)} y2={y(t)} />
            <text className="chart-tick" x={box.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {t}
            </text>
          </g>
        ))}
        {/* 누를 수 있는 칸은 막대보다 넓게 (칸 전체) */}
        {geom && <rect className="chart-hover-band" x={geom.center - geom.band / 2} y={box.top} width={geom.band} height={box.bottom - box.top} />}
        {bars.map((g) => (
          <path key={months[g.index].month} className={`chart-bar${active !== null && active !== g.index ? " dim" : ""}`} d={barPath(g)} />
        ))}
        {bars.map(
          (g) =>
            showLabel(g.index) && (
              <text key={months[g.index].month} className="chart-tick" x={g.center} y={HEIGHT - 6} textAnchor="middle">
                {monthLabel(months[g.index].month)}
              </text>
            ),
        )}
        {/* 이번 달 막대에만 숫자 */}
        {months[last].count > 0 && (
          <text className="chart-value" x={bars[last].center} y={bars[last].y - 6} textAnchor="middle">
            {months[last].count}
          </text>
        )}
      </svg>
      {current && geom && (
        <div
          className="chart-tooltip"
          style={{
            top: TITLE_OFFSET + Math.min(Math.max(geom.y - 40, 0), HEIGHT - PAD.bottom - 64),
            ...(geom.center < width / 2 ? { left: geom.center + geom.band / 2 + 4 } : { right: width - geom.center + geom.band / 2 + 4 }),
          }}
          role="status"
        >
          <strong>{current.count}병</strong>
          <span>{monthLongLabel(current.month)}</span>
          {current.avg_rating !== null && <span>평균 {current.avg_rating.toFixed(1)}점</span>}
        </div>
      )}
      <details className="chart-table">
        <summary>표로 보기</summary>
        <table className="result">
          <thead>
            <tr>
              <th>달</th>
              <th>기록</th>
              <th>평균 별점</th>
            </tr>
          </thead>
          <tbody>
            {[...months].reverse().map((m) => (
              <tr key={m.month}>
                <td>{monthLongLabel(m.month)}</td>
                <td>{m.count}병</td>
                <td>{m.avg_rating === null ? "–" : m.avg_rating.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
