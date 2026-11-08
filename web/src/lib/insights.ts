// 취향 분석 (3단계 M14): 지금 분석할 수 있는지와 마지막으로 받은 목록 보관(오프라인용).
import type { Insight, InsightsPage } from "../api";
import { getMeta, setMeta } from "./db";

/** need_more: 별점 있는 기록이 모자람, first: 아직 분석한 적 없음, stale: 분석 뒤 새 기록이 있음, fresh: 최신 */
export type InsightState = "need_more" | "first" | "stale" | "fresh";

export function insightState(page: InsightsPage): InsightState {
  if (page.rated < page.min_rated) return "need_more"; // 지난 분석은 보여 주되 다시 분석은 못 함
  if (page.items.length === 0) return "first";
  return page.new_since > 0 ? "stale" : "fresh";
}

/** 새로 분석한 결과를 목록 맨 앞에 넣는다 (다시 받기 전에 바로 보여 주려고) */
export function withNewInsight(page: InsightsPage, insight: Insight): InsightsPage {
  return { ...page, items: [insight, ...page.items.filter((i) => i.id !== insight.id)], new_since: 0 };
}

type Saved = { page: InsightsPage; savedAt: number };

export async function loadSavedInsights(): Promise<Saved | null> {
  return (await getMeta<Saved>("insights")) ?? null;
}

export async function saveInsights(page: InsightsPage): Promise<void> {
  await setMeta("insights", { page, savedAt: Date.now() } satisfies Saved);
}
