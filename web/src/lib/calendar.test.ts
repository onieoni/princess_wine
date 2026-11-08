import { describe, expect, it } from "vitest";
import { addMonths, dayKey, groupByDay, monthGrid, monthRange, nearestPoint, ratingPoints } from "./calendar";

describe("달력", () => {
  it("2026년 11월: 일요일에 시작해 5주, 30일", () => {
    const weeks = monthGrid({ year: 2026, month: 10 });
    expect(weeks).toHaveLength(5);
    expect(weeks[0][0]?.getDate()).toBe(1); // 2026-11-01은 일요일
    const days = weeks.flat().filter(Boolean);
    expect(days).toHaveLength(30);
    expect(weeks.every((w) => w.length === 7)).toBe(true);
  });

  it("달 넘기기와 범위", () => {
    expect(addMonths({ year: 2026, month: 0 }, -1)).toEqual({ year: 2025, month: 11 });
    expect(addMonths({ year: 2026, month: 11 }, 1)).toEqual({ year: 2027, month: 0 });
    expect(monthRange({ year: 2026, month: 1 })).toEqual({ from: "2026-02-01", to: "2026-02-28" });
  });

  it("마신 날(이 폰 시간대)로 묶음", () => {
    const at = (y: number, m: number, d: number, h: number) => new Date(y, m, d, h).toISOString();
    const groups = groupByDay([
      { id: "a", tasted_at: at(2026, 10, 8, 23) },
      { id: "b", tasted_at: at(2026, 10, 8, 1) },
      { id: "c", tasted_at: at(2026, 10, 9, 0) },
    ]);
    expect(groups.get("2026-11-08")?.map((t) => t.id)).toEqual(["a", "b"]);
    expect(groups.get(dayKey(new Date(2026, 10, 9)))?.map((t) => t.id)).toEqual(["c"]);
  });
});

describe("평점 변화 그래프", () => {
  const box = { left: 10, right: 110, top: 0, bottom: 90 };

  it("별점 있는 기록만 날짜 순으로, 시간 비례 위치", () => {
    const points = ratingPoints(
      [
        { id: "late", tasted_at: "2026-03-01T00:00:00Z", rating: 5 },
        { id: "none", tasted_at: "2026-02-01T00:00:00Z", rating: null },
        { id: "early", tasted_at: "2026-01-01T00:00:00Z", rating: 0.5 },
      ],
      box,
    );
    expect(points.map((p) => p.id)).toEqual(["early", "late"]);
    expect(points[0]).toMatchObject({ x: 10, y: 90 }); // 0.5점 = 맨 아래
    expect(points[1]).toMatchObject({ x: 110, y: 0 }); // 5점 = 맨 위
  });

  it("모두 같은 날이면 가운데, 가까운 점 찾기", () => {
    const points = ratingPoints([{ id: "a", tasted_at: "2026-01-01T00:00:00Z", rating: 2.75 }], box);
    expect(points[0].x).toBe(60);
    expect(points[0].y).toBe(45);
    const many = ratingPoints(
      [
        { id: "a", tasted_at: "2026-01-01T00:00:00Z", rating: 3 },
        { id: "b", tasted_at: "2026-01-11T00:00:00Z", rating: 4 },
      ],
      box,
    );
    expect(nearestPoint(many, 40)?.id).toBe("a");
    expect(nearestPoint(many, 90)?.id).toBe("b");
  });
});
