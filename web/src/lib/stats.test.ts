import { beforeEach, describe, expect, it } from "vitest";
import type { Stats, ValueWine } from "../api";
import { db } from "./db";
import { barLayout, barPath, countTicks, loadSavedStats, monthLabel, priceText, saveStats, searchLink, valueRanking } from "./stats";

const wine = (id: string) => ({ id, name: id, producer: null, vintage: null, type: "red" as const });
const v = (id: string, avg: number, price_krw: number | null, price_band: ValueWine["price_band"] = null): ValueWine => ({
  wine: wine(id),
  count: 1,
  avg_rating: avg,
  price_krw,
  price_band,
  price_source: price_krw !== null ? "cellar" : price_band ? "band" : null,
});

describe("가성비 순위", () => {
  const value = [v("a", 4.5, 12_000), v("b", 3.5, 15_000), v("c", 4.0, null, "10k_30k"), v("d", 4.5, null)];

  it("기준 별점 이상, 가격 아는 것만, 서버가 보낸 순서대로", () => {
    expect(valueRanking(value, 4).items.map((x) => x.wine.id)).toEqual(["a", "c"]);
    expect(valueRanking(value, 4).unpriced).toBe(1);
    expect(valueRanking(value, 3.5).items.map((x) => x.wine.id)).toEqual(["a", "b", "c"]);
    expect(valueRanking(value, 4.5).items.map((x) => x.wine.id)).toEqual(["a"]);
    expect(valueRanking(value, 3.5, 2).items).toHaveLength(2);
  });

  it("가격 표시: 셀러 가격은 원, 아니면 가격대", () => {
    expect(priceText(value[0])).toBe("12,000원");
    expect(priceText(value[2])).toBe("1~2만원대");
    expect(priceText(value[3])).toBe("가격 모름");
  });
});

describe("월별 막대", () => {
  it("세로축 눈금은 0부터 4칸 이하", () => {
    expect(countTicks(0)).toEqual([0, 1]);
    expect(countTicks(3)).toEqual([0, 1, 2, 3]);
    expect(countTicks(7)).toEqual([0, 2, 4, 6, 8]);
    expect(countTicks(13)).toEqual([0, 5, 10, 15]);
    expect(countTicks(45)).toEqual([0, 20, 40, 60]);
  });

  it("막대는 24px 이하, 칸 가운데, 높이는 값에 비례", () => {
    const box = { left: 0, right: 300, top: 0, bottom: 100 };
    const bars = barLayout([0, 2, 4], box, 4);
    expect(bars.map((b) => b.center)).toEqual([50, 150, 250]);
    expect(bars.every((b) => b.width === 24)).toBe(true);
    expect(bars.map((b) => b.height)).toEqual([0, 50, 100]);
    expect(bars[1].y).toBe(50);
    // 칸이 좁으면 칸의 60%
    expect(barLayout(Array(12).fill(1), { left: 0, right: 240, top: 0, bottom: 100 }, 1)[0].width).toBe(12);
  });

  it("값이 0이면 막대를 그리지 않고, 낮은 막대는 둥근 정도를 줄인다", () => {
    expect(barPath({ x: 0, y: 100, width: 24, height: 0 })).toBe("");
    expect(barPath({ x: 0, y: 98, width: 24, height: 2 })).toContain("A2,2");
    expect(barPath({ x: 0, y: 0, width: 24, height: 100 })).toBe("M0,100V4A4,4 0 0 1 4,0H20A4,4 0 0 1 24,4V100Z");
  });

  it("달 이름과 검색 링크", () => {
    expect(monthLabel("2026-01")).toBe("1월");
    expect(searchLink("country", "칠레", "2026-09-01")).toBe(`/search?country=${encodeURIComponent("칠레")}&from=2026-09-01`);
    expect(searchLink("type", "red", null)).toBe("/search?type=red");
  });
});

describe("마지막 통계 보관", () => {
  beforeEach(async () => {
    await db.meta.clear();
  });

  it("기간별로 보관하고 꺼낸다", async () => {
    const stats = { period: "3m", tastings: 3 } as Stats;
    expect(await loadSavedStats("3m")).toBeNull();
    await saveStats(stats);
    const saved = await loadSavedStats("3m");
    expect(saved?.stats.tastings).toBe(3);
    expect(saved?.savedAt).toBeGreaterThan(0);
    expect(await loadSavedStats("all")).toBeNull();
  });
});
