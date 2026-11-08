import { describe, expect, it } from "vitest";
import type { WineListItem } from "../api";
import { compact, searchWines } from "./wineIndex";

const wine = (id: string, name: string, producer: string | null, vintage: number | null = null): WineListItem => ({
  id, name, producer, vintage, type: null, country: null, region: null, cover_thumb_url: null,
  count: 1, avg_rating: 4, last_rating: 4, last_tasted_at: null,
});

describe("내 와인 이름으로 찾기", () => {
  it("악센트·대소문자·띄어쓰기를 무시한다", () => {
    expect(compact("Château  Margaux")).toBe("chateaumargaux");
    expect(compact("몬테스 알파 (2021)")).toBe("몬테스알파2021");
  });

  it("생산자·이름·빈티지 어디에 있어도 찾는다", () => {
    const items = [wine("a", "몬테스 알파 카베르네", "Montes", 2021), wine("b", "G7", "Del Pedregal"), wine("c", "Grange", "Penfolds")];
    expect(searchWines(items, "몬테스알파").map((w) => w.id)).toEqual(["a"]);
    expect(searchWines(items, "del pedregal").map((w) => w.id)).toEqual(["b"]);
    expect(searchWines(items, "montes 2021").map((w) => w.id)).toEqual(["a"]);
    expect(searchWines(items, "  ")).toHaveLength(3);
  });
});
