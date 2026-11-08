// 내 와인 목록 (와인별 기록 수·평균·지난번 점수). 폰에 저장해 두고 오프라인에서도 이름으로 찾는다.
// 쓰는 곳: 기록 화면의 '기존 와인에서 고르기', 매장에서 찾아보기의 '이름으로 찾기'
import { useEffect, useState } from "react";
import { listWines, type WineListItem } from "../api";
import { getMeta, setMeta } from "./db";

const KEY = "wineIndex";

export async function refreshWineIndex(): Promise<WineListItem[]> {
  const items = await listWines();
  await setMeta(KEY, { at: Date.now(), items });
  return items;
}

export async function cachedWineIndex(): Promise<WineListItem[]> {
  return (await getMeta<{ items: WineListItem[] }>(KEY))?.items ?? [];
}

/** 비교용: 악센트·대소문자·띄어쓰기·기호를 없앤다 ('Château  Margaux' → 'chateaumargaux', '몬테스 알파' → '몬테스알파') */
export function compact(value: string | null | undefined): string {
  return (value ?? "")
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "");
}

/** 생산자·이름·빈티지에 검색어의 낱말이 모두 들어 있는 와인 (띄어쓰기·악센트 무시) */
export function searchWines(items: WineListItem[], query: string): WineListItem[] {
  const words = query.split(/\s+/).map(compact).filter(Boolean);
  if (words.length === 0) return items;
  return items.filter((w) => {
    const hay = compact(`${w.producer ?? ""} ${w.name ?? ""} ${w.vintage ?? ""}`);
    return words.every((word) => hay.includes(word));
  });
}

/** 폰에 저장된 목록을 바로 보여 주고, 연결되면 새로 받는다. */
export function useWineIndex(enabled = true) {
  const [items, setItems] = useState<WineListItem[]>([]);
  const [offline, setOffline] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    void cachedWineIndex().then((cached) => alive && cached.length > 0 && setItems(cached));
    refreshWineIndex()
      .then((fresh) => {
        if (!alive) return;
        setItems(fresh);
        setOffline(false);
      })
      .catch(() => alive && setOffline(true))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [enabled]);

  return { items, offline, loading };
}
