import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import {
  PRICE_BAND_LABELS,
  REPURCHASE_LABELS,
  WINE_TYPE_LABELS,
  errorMessage,
  isTransientError,
  type Facet,
  type Facets,
  type PriceBand,
  type Repurchase,
  type TastingSummary,
  type WineType,
} from "../api";
import TastingRow from "../components/TastingRow";
import {
  activeFilterCount,
  cachedFacets,
  filtersFromParams,
  filtersToParams,
  refreshFacets,
  searchLocal,
  searchServer,
  type SearchFilters,
} from "../lib/search";

const RATING_STEPS = [3, 3.5, 4, 4.5];
const MANY = 12; // 국가·품종은 이만큼만 먼저 보여 준다

const toggle = <T,>(list: T[], value: T): T[] => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);

function ymd(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** 검색: 와인명·생산자·품종·산지·메모·총평·향·음식으로 찾고, 종류·국가·품종·별점·재구매·가격대·기간으로 거른다. */
export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => filtersFromParams(params), [params]);
  const key = params.toString();
  const [query, setQuery] = useState(filters.q);
  const [panel, setPanel] = useState(false);
  const [facets, setFacets] = useState<Facets | null>(null);
  const [items, setItems] = useState<TastingSummary[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const update = useCallback(
    (patch: Partial<SearchFilters>) => setParams(filtersToParams({ ...filtersFromParams(params), ...patch }), { replace: true }),
    [params, setParams],
  );

  // 입력을 멈추면(0.3초) 검색
  useEffect(() => {
    if (query === filters.q) return;
    const timer = window.setTimeout(() => update({ q: query }), 300);
    return () => window.clearTimeout(timer);
  }, [query]); // eslint-disable-line react-hooks/exhaustive-deps

  // 다른 곳에서 검색어가 바뀌면(필터 지우기, 뒤로 가기) 입력칸도 맞춘다
  useEffect(() => {
    setQuery((current) => (current.trim() === filters.q.trim() ? current : filters.q));
  }, [filters.q]);

  useEffect(() => {
    void cachedFacets().then((cached) => cached && setFacets((now) => now ?? cached));
    refreshFacets()
      .then(setFacets)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    let alive = true;
    searchServer(filters, 0)
      .then((page) => {
        if (!alive) return;
        setItems(page.items);
        setTotal(page.total);
        setNextOffset(page.next_offset);
        setOffline(false);
        setError(null);
      })
      .catch(async (err: unknown) => {
        if (!alive) return;
        if (!isTransientError(err)) {
          setError(errorMessage(err));
          return;
        }
        // 연결이 없으면 폰에 있는 기록에서 같은 규칙으로 찾는다
        const local = await searchLocal(filters);
        if (!alive) return;
        setItems(local);
        setTotal(local.length);
        setNextOffset(null);
        setOffline(true);
      });
    return () => {
      alive = false;
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  // 끝까지 내리면 다음 쪽
  const busy = useRef(false);
  const loadMore = useCallback(async () => {
    if (nextOffset === null || busy.current) return;
    busy.current = true;
    try {
      const page = await searchServer(filters, nextOffset);
      setItems((prev) => [...prev, ...page.items]);
      setNextOffset(page.next_offset);
    } catch {
      setNextOffset(null);
    } finally {
      busy.current = false;
    }
  }, [filters, nextOffset]);

  const sentinel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = sentinel.current;
    if (!el || nextOffset === null) return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) void loadMore();
    }, { rootMargin: "400px" });
    observer.observe(el);
    return () => observer.disconnect();
  }, [nextOffset, loadMore]);

  const count = activeFilterCount(filters);
  const chips = activeChips(filters, facets, update);

  return (
    <main className="app">
      <header className="top">
        <h1>검색</h1>
      </header>

      <input
        type="search"
        className="search-input"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="와인, 품종, 산지, 향, 메모…"
        aria-label="기록 검색"
        enterKeyHint="search"
      />

      <div className="search-bar">
        <button type="button" className={`secondary small${panel ? " on" : ""}`} onClick={() => setPanel((v) => !v)}>
          필터{count > 0 ? ` ${count}` : ""} {panel ? "▲" : "▼"}
        </button>
        <div className="view-toggle" role="group" aria-label="정렬">
          <button type="button" aria-pressed={filters.sort === "latest"} onClick={() => update({ sort: "latest" })}>
            최신순
          </button>
          <button type="button" aria-pressed={filters.sort === "rating"} onClick={() => update({ sort: "rating" })}>
            평점순
          </button>
        </div>
      </div>

      {panel && <FilterPanel filters={filters} facets={facets} update={update} />}

      {chips.length > 0 && (
        <div className="chips active">
          {chips.map((c) => (
            <button key={c.id} type="button" onClick={c.remove} aria-label={`${c.label} 필터 빼기`}>
              {c.label} ×
            </button>
          ))}
        </div>
      )}

      {error && <p className="error">{error}</p>}

      <section className="section">
        <h2>
          {total === null ? "찾는 중…" : `${total}개`}
          {offline && <span className="muted small-text"> · 📴 폰에 있는 기록에서만 찾았어요</span>}
        </h2>
        {total === 0 && <p className="empty">맞는 기록이 없어요.</p>}
        <div className="list">
          {items.map((t) => (
            <TastingRow key={t.id} tasting={t} showDraft />
          ))}
        </div>
        <div ref={sentinel} className="sentinel" />
      </section>
    </main>
  );
}

function FilterPanel({
  filters,
  facets,
  update,
}: {
  filters: SearchFilters;
  facets: Facets | null;
  update: (patch: Partial<SearchFilters>) => void;
}) {
  const today = new Date();
  const quick = [
    { label: "최근 1개월", from: ymd(new Date(today.getFullYear(), today.getMonth() - 1, today.getDate())) },
    { label: "최근 3개월", from: ymd(new Date(today.getFullYear(), today.getMonth() - 3, today.getDate())) },
    { label: "올해", from: `${today.getFullYear()}-01-01` },
  ];
  return (
    <section className="card filter-panel">
      {!facets && <p className="muted small-text">필터 목록을 불러오는 중…</p>}
      {facets && facets.types.length > 0 && (
        <FacetGroup
          title="종류"
          items={facets.types.map((f) => ({ ...f, label: WINE_TYPE_LABELS[f.key as WineType] ?? f.label }))}
          selected={filters.types}
          onToggle={(k) => update({ types: toggle(filters.types, k as WineType) })}
        />
      )}
      {facets && facets.countries.length > 0 && (
        <FacetGroup
          title="국가"
          items={facets.countries}
          selected={filters.countries}
          onToggle={(k) => update({ countries: toggle(filters.countries, k) })}
        />
      )}
      {facets && facets.grapes.length > 0 && (
        <FacetGroup
          title="품종"
          items={facets.grapes}
          selected={filters.grapes}
          onToggle={(k) => update({ grapes: toggle(filters.grapes, k) })}
        />
      )}
      <div className="filter-group">
        <h3>별점</h3>
        <div className="chips">
          {RATING_STEPS.map((r) => (
            <button
              key={r}
              type="button"
              className={filters.ratingMin === r ? "selected" : ""}
              aria-pressed={filters.ratingMin === r}
              onClick={() => update({ ratingMin: filters.ratingMin === r ? null : r })}
            >
              ★ {r.toFixed(1)} 이상
            </button>
          ))}
        </div>
      </div>
      <div className="filter-group">
        <h3>또 살까요?</h3>
        <div className="chips">
          {(Object.keys(REPURCHASE_LABELS) as Repurchase[]).map((r) => (
            <button
              key={r}
              type="button"
              className={filters.repurchase.includes(r) ? "selected" : ""}
              aria-pressed={filters.repurchase.includes(r)}
              onClick={() => update({ repurchase: toggle(filters.repurchase, r) })}
            >
              {REPURCHASE_LABELS[r]}
            </button>
          ))}
        </div>
      </div>
      <div className="filter-group">
        <h3>가격대</h3>
        <div className="chips">
          {(Object.keys(PRICE_BAND_LABELS) as PriceBand[]).map((p) => (
            <button
              key={p}
              type="button"
              className={filters.priceBands.includes(p) ? "selected" : ""}
              aria-pressed={filters.priceBands.includes(p)}
              onClick={() => update({ priceBands: toggle(filters.priceBands, p) })}
            >
              {PRICE_BAND_LABELS[p]}
            </button>
          ))}
        </div>
      </div>
      <div className="filter-group">
        <h3>마신 날</h3>
        <div className="chips">
          {quick.map((q) => (
            <button
              key={q.label}
              type="button"
              className={filters.from === q.from && !filters.to ? "selected" : ""}
              onClick={() => update({ from: q.from, to: null })}
            >
              {q.label}
            </button>
          ))}
        </div>
        <div className="form-row">
          <label>
            부터
            <input type="date" value={filters.from ?? ""} onChange={(e) => update({ from: e.target.value || null })} />
          </label>
          <label>
            까지
            <input type="date" value={filters.to ?? ""} onChange={(e) => update({ to: e.target.value || null })} />
          </label>
        </div>
      </div>
      {activeFilterCount(filters) > 0 && (
        <button
          type="button"
          className="text-button"
          onClick={() =>
            update({ types: [], countries: [], grapes: [], ratingMin: null, repurchase: [], priceBands: [], from: null, to: null })
          }
        >
          필터 모두 지우기
        </button>
      )}
    </section>
  );
}

function FacetGroup({
  title,
  items,
  selected,
  onToggle,
}: {
  title: string;
  items: Facet[];
  selected: string[];
  onToggle: (key: string) => void;
}) {
  const [all, setAll] = useState(false);
  // 고른 값은 '더 보기' 전에도 보이게
  const shown = all ? items : items.filter((f, i) => i < MANY || selected.includes(f.key));
  return (
    <div className="filter-group">
      <h3>{title}</h3>
      <div className="chips">
        {shown.map((f) => (
          <button
            key={f.key}
            type="button"
            className={selected.includes(f.key) ? "selected" : ""}
            aria-pressed={selected.includes(f.key)}
            onClick={() => onToggle(f.key)}
          >
            {f.label} <small>{f.count}</small>
          </button>
        ))}
        {!all && items.length > shown.length && (
          <button type="button" className="more" onClick={() => setAll(true)}>
            더 보기 ({items.length - shown.length})
          </button>
        )}
      </div>
    </div>
  );
}

/** 고른 필터를 결과 위에 칩으로 보여 주고, 누르면 그 필터를 뺀다. */
function activeChips(f: SearchFilters, facets: Facets | null, update: (patch: Partial<SearchFilters>) => void) {
  const label = (list: Facet[] | undefined, k: string) => list?.find((x) => x.key === k)?.label ?? k;
  const chips: { id: string; label: string; remove: () => void }[] = [];
  f.types.forEach((t) => chips.push({ id: `t-${t}`, label: WINE_TYPE_LABELS[t], remove: () => update({ types: f.types.filter((x) => x !== t) }) }));
  f.countries.forEach((c) =>
    chips.push({ id: `c-${c}`, label: label(facets?.countries, c), remove: () => update({ countries: f.countries.filter((x) => x !== c) }) }),
  );
  f.grapes.forEach((g) =>
    chips.push({ id: `g-${g}`, label: label(facets?.grapes, g), remove: () => update({ grapes: f.grapes.filter((x) => x !== g) }) }),
  );
  if (f.ratingMin !== null) chips.push({ id: "r", label: `★ ${f.ratingMin.toFixed(1)} 이상`, remove: () => update({ ratingMin: null }) });
  f.repurchase.forEach((r) =>
    chips.push({ id: `p-${r}`, label: REPURCHASE_LABELS[r], remove: () => update({ repurchase: f.repurchase.filter((x) => x !== r) }) }),
  );
  f.priceBands.forEach((p) =>
    chips.push({ id: `b-${p}`, label: PRICE_BAND_LABELS[p], remove: () => update({ priceBands: f.priceBands.filter((x) => x !== p) }) }),
  );
  if (f.from || f.to) chips.push({ id: "d", label: `${f.from ?? "처음"} ~ ${f.to ?? "오늘"}`, remove: () => update({ from: null, to: null }) });
  return chips;
}
