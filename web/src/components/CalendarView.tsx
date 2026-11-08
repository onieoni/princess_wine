import { useEffect, useMemo, useState } from "react";
import { formatDate, type TastingSummary } from "../api";
import { addMonths, dayKey, groupByDay, monthGrid, monthRange, type Month } from "../lib/calendar";
import { useObjectUrl } from "../lib/hooks";
import { mergeSummaries } from "../lib/merge";
import { EMPTY_FILTERS, searchServer, startOfDay } from "../lib/search";
import TastingRow from "./TastingRow";

type LocalThumb = { id: string; blob: Blob };
const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

/** 달력 보기: 한 달 격자에 마신 날을 라벨 사진으로, 날짜를 누르면 그날 기록. */
export default function CalendarView({
  tastings,
  thumbs,
}: {
  tastings: TastingSummary[];
  thumbs: Map<string, LocalThumb>;
}) {
  const today = new Date();
  const [month, setMonth] = useState<Month>({ year: today.getFullYear(), month: today.getMonth() });
  const [selected, setSelected] = useState<string | null>(dayKey(today));

  // 그 달 기록을 서버에서 받아 폰 저장소에 넣는다 (화면은 폰 저장소를 그린다 → 오프라인에서도 보임)
  useEffect(() => {
    let alive = true;
    const { from, to } = monthRange(month);
    void (async () => {
      let offset: number | null = 0;
      while (offset !== null && alive) {
        const page = await searchServer({ ...EMPTY_FILTERS, from, to }, offset, 100);
        await mergeSummaries(page.items);
        offset = page.next_offset;
      }
    })().catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [month.year, month.month]); // eslint-disable-line react-hooks/exhaustive-deps

  const inMonth = useMemo(() => {
    const start = startOfDay(monthRange(month).from).getTime();
    const end = new Date(month.year, month.month + 1, 1).getTime();
    return tastings.filter((t) => {
      const time = Date.parse(t.tasted_at);
      return time >= start && time < end;
    });
  }, [tastings, month]);
  const byDay = useMemo(() => groupByDay(inMonth), [inMonth]);
  const weeks = monthGrid(month);
  const rated = inMonth.filter((t) => t.rating !== null);
  const avg = rated.length ? rated.reduce((s, t) => s + (t.rating ?? 0), 0) / rated.length : null;
  const todayKey = dayKey(today);
  const dayItems = selected ? (byDay.get(selected) ?? []) : [];

  function move(delta: number) {
    const next = addMonths(month, delta);
    setMonth(next);
    // 그 달에 오늘이 있으면 오늘, 아니면 선택 없음
    setSelected(next.year === today.getFullYear() && next.month === today.getMonth() ? todayKey : null);
  }

  return (
    <div className="calendar">
      <div className="cal-head">
        <button type="button" className="text-button" onClick={() => move(-1)} aria-label="이전 달">
          ‹
        </button>
        <button
          type="button"
          className="cal-title"
          onClick={() => {
            setMonth({ year: today.getFullYear(), month: today.getMonth() });
            setSelected(todayKey);
          }}
          aria-label="이번 달로"
        >
          {month.year}년 {month.month + 1}월
        </button>
        <button type="button" className="text-button" onClick={() => move(1)} aria-label="다음 달">
          ›
        </button>
      </div>
      <p className="muted small-text center">
        {inMonth.length > 0
          ? `${inMonth.length}병 마셨어요${avg !== null ? ` · 평균 ${avg.toFixed(1)}` : ""}`
          : "이 달에는 기록이 없어요"}
      </p>

      <div className="cal-grid">
        {WEEKDAYS.map((w, i) => (
          <span key={w} className={`cal-weekday${i === 0 ? " sun" : ""}`}>
            {w}
          </span>
        ))}
        {weeks.flat().map((date, i) =>
          date ? (
            <DayCell
              key={dayKey(date)}
              date={date}
              items={byDay.get(dayKey(date)) ?? []}
              thumbs={thumbs}
              today={dayKey(date) === todayKey}
              selected={dayKey(date) === selected}
              onSelect={() => setSelected(dayKey(date))}
            />
          ) : (
            <span key={`empty-${i}`} className="cal-empty" />
          ),
        )}
      </div>

      {selected && (
        <section className="section">
          <h2>{formatDate(startOfDay(selected).toISOString())}</h2>
          {dayItems.length === 0 ? (
            <p className="muted">이날은 기록이 없어요.</p>
          ) : (
            <div className="list">
              {dayItems.map((t) => (
                <TastingRow key={t.id} tasting={t} localThumb={thumbs.get(t.id)} showDraft />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function DayCell({
  date,
  items,
  thumbs,
  today,
  selected,
  onSelect,
}: {
  date: Date;
  items: TastingSummary[];
  thumbs: Map<string, LocalThumb>;
  today: boolean;
  selected: boolean;
  onSelect: () => void;
}) {
  const first = items[0];
  const local = first ? thumbs.get(first.id) : undefined;
  const localUrl = useObjectUrl(local?.blob, local?.id);
  const thumb = first?.thumb_url ?? localUrl;
  const label = `${date.getMonth() + 1}월 ${date.getDate()}일${items.length ? `, 기록 ${items.length}개` : ""}`;
  return (
    <button
      type="button"
      className={`cal-day${today ? " today" : ""}${selected ? " selected" : ""}${items.length ? " has" : ""}${date.getDay() === 0 ? " sun" : ""}`}
      onClick={onSelect}
      aria-label={label}
      aria-pressed={selected}
    >
      <span className="cal-num">{date.getDate()}</span>
      {first &&
        (thumb ? (
          <img className="cal-thumb" src={thumb} alt="" loading="lazy" />
        ) : (
          <span className="cal-thumb placeholder" aria-hidden="true">
            🍷
          </span>
        ))}
      {items.length > 1 && <span className="cal-count">{items.length}</span>}
    </button>
  );
}
