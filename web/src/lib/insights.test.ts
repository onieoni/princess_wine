import { beforeEach, describe, expect, it } from "vitest";
import type { Insight, InsightsPage } from "../api";
import { db } from "./db";
import { insightState, loadSavedInsights, saveInsights, withNewInsight } from "./insights";

const insight = (id: string): Insight => ({
  id,
  generated_at: "2026-11-08T10:00:00Z",
  based_on_count: 6,
  model: "fake",
  content: { summary: "요약", likes: [], dislikes: [], recommendations: [], note: null },
});
const page = (over: Partial<InsightsPage> = {}): InsightsPage => ({
  items: [],
  tastings: 6,
  rated: 6,
  min_rated: 5,
  new_since: 0,
  ...over,
});

describe("취향 분석 상태", () => {
  it("기록이 모자라면 분석하지 않는다 (지난 분석이 있어도)", () => {
    expect(insightState(page({ rated: 4 }))).toBe("need_more");
    expect(insightState(page({ rated: 4, items: [insight("a")] }))).toBe("need_more");
  });

  it("처음 / 새 기록 있음 / 최신", () => {
    expect(insightState(page())).toBe("first");
    expect(insightState(page({ items: [insight("a")], new_since: 2 }))).toBe("stale");
    expect(insightState(page({ items: [insight("a")] }))).toBe("fresh");
  });

  it("새 분석은 맨 앞에, 새 기록 수는 0으로", () => {
    const next = withNewInsight(page({ items: [insight("a")], new_since: 3 }), insight("b"));
    expect(next.items.map((i) => i.id)).toEqual(["b", "a"]);
    expect(next.new_since).toBe(0);
  });
});

describe("분석 보관", () => {
  beforeEach(async () => {
    await db.meta.clear();
  });

  it("마지막으로 받은 목록을 보관하고 꺼낸다", async () => {
    expect(await loadSavedInsights()).toBeNull();
    await saveInsights(page({ items: [insight("a")] }));
    expect((await loadSavedInsights())?.page.items[0].id).toBe("a");
  });
});
