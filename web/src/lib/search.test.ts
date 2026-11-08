// 폰에서 찾기(오프라인)가 서버와 같은 규칙인지: 띄어쓰기·표기 묶음·낱말 모두·필터·정렬
import { describe, expect, it } from "vitest";
import type { Wine } from "../api";
import { emptyTasting } from "./merge";
import {
  EMPTY_FILTERS,
  activeFilterCount,
  filtersFromParams,
  filtersToParams,
  localMatch,
  makeCanon,
  sortTastings,
  type SearchFilters,
} from "./search";

// 서버 표기 묶음표의 일부
const canon = makeCanon([
  ["까베르네", "카베르네"],
  ["cabernet", "카베르네"],
  ["sauvignon", "소비뇽"],
  ["france", "프랑스"],
  ["쉬라즈", "시라즈"],
  ["쉬라", "시라"],
]);

const wine: Wine = {
  id: "w", name: "Alpha Cabernet Sauvignon", producer: "Montes", vintage: 2021, country: "France", region: "콜차과",
  grapes: ["Cabernet Sauvignon"], type: "red", abv: null, cover_thumb_url: null, tastings: [],
  created_at: "", updated_at: "",
};

function tasting(extra: Partial<ReturnType<typeof emptyTasting>> = {}) {
  return { ...emptyTasting("t", "2026-10-05T10:00:00Z"), wine: { id: "w", name: wine.name, producer: "Montes", vintage: 2021, type: "red" as const }, ...extra };
}

const f = (extra: Partial<SearchFilters>): SearchFilters => ({ ...EMPTY_FILTERS, ...extra });

describe("폰에서 찾기", () => {
  it("표기 묶음과 띄어쓰기 무시", () => {
    expect(canon("까베르네 쇼비뇽".replace("쇼", "소"))).toBe("카베르네소비뇽");
    expect(canon("쉬라즈")).toBe("시라즈");
    const t = tasting({ note: "블랙커런트 향", aromas: ["오크"] });
    expect(localMatch(t, wine, f({ q: "까베르네" }), canon)).toBe(true);
    expect(localMatch(t, wine, f({ q: "블랙 커런트" }), canon)).toBe(true);
    expect(localMatch(t, wine, f({ q: "프랑스 오크" }), canon)).toBe(true);
    expect(localMatch(t, wine, f({ q: "오크 체리" }), canon)).toBe(false); // 낱말 모두
  });

  it("필터", () => {
    const t = tasting({ rating: 4, repurchase: "yes", price_band: "10k_30k" });
    expect(localMatch(t, wine, f({ types: ["white"] }), canon)).toBe(false);
    expect(localMatch(t, wine, f({ countries: [canon("프랑스")] }), canon)).toBe(true);
    expect(localMatch(t, wine, f({ grapes: [canon("까베르네 소비뇽")] }), canon)).toBe(true);
    expect(localMatch(t, wine, f({ ratingMin: 4.5 }), canon)).toBe(false);
    expect(localMatch(t, wine, f({ repurchase: ["no"] }), canon)).toBe(false);
    expect(localMatch(t, wine, f({ priceBands: ["10k_30k"] }), canon)).toBe(true);
    // 와인 상세가 폰에 없으면 국가 필터에는 걸리지 않음 (종류는 요약으로 판단)
    expect(localMatch(t, null, f({ countries: [canon("프랑스")] }), canon)).toBe(false);
    expect(localMatch(t, null, f({ types: ["red"] }), canon)).toBe(true);
  });

  it("평점순은 별점 없는 기록을 맨 뒤로", () => {
    const a = tasting({ id: "a", rating: 3, tasted_at: "2026-10-01T00:00:00Z" });
    const b = tasting({ id: "b", rating: null, tasted_at: "2026-11-01T00:00:00Z" });
    const c = tasting({ id: "c", rating: 4.5, tasted_at: "2026-09-01T00:00:00Z" });
    expect(sortTastings([a, b, c], "rating").map((t) => t.id)).toEqual(["c", "a", "b"]);
    expect(sortTastings([a, b, c], "latest").map((t) => t.id)).toEqual(["b", "a", "c"]);
  });

  it("검색 조건을 주소로 저장했다가 그대로 되살림", () => {
    const filters = f({ q: "체리", types: ["red", "white"], ratingMin: 4, from: "2026-10-01", sort: "rating" });
    expect(filtersFromParams(filtersToParams(filters))).toEqual(filters);
    expect(activeFilterCount(filters)).toBe(4);
  });
});
