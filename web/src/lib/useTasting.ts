import { useLiveQuery } from "dexie-react-hooks";
import { useCallback, useEffect, useState } from "react";
import { errorMessage, isTransientError, type TastingPatch } from "../api";
import { saveTasting } from "./actions";
import { db } from "./db";
import { useSyncState } from "./hooks";
import { refreshTasting } from "./merge";

const POLL_MS = 1500;

/**
 * 기록 하나. 폰 저장소의 값을 바로 보여 주고, 연결되면 서버 값을 받아 맞춘다.
 * AI 작업(라벨 인식·정리)이 남아 있으면 끝날 때까지 다시 받는다.
 */
export function useTasting(id: string) {
  // undefined = 폰 저장소를 읽는 중, null = 폰에 없음
  const data = useLiveQuery(async () => (await db.tastings.get(id)) ?? null, [id]);
  const pending = useLiveQuery(() => db.outbox.where("tastingId").equals(id).sortBy("seq"), [id]) ?? [];
  const sync = useSyncState();
  const [gone, setGone] = useState(false);
  const [fetching, setFetching] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);

  const refresh = useCallback(async () => {
    try {
      if ((await refreshTasting(id)) === "gone") setGone(true);
      setLoadError(null);
      setOffline(false);
    } catch (err) {
      if (isTransientError(err)) setOffline(true);
      else setLoadError(errorMessage(err));
    } finally {
      setFetching(false);
    }
  }, [id]);

  useEffect(() => {
    setGone(false);
    setFetching(true);
    void refresh();
  }, [refresh]);

  // 다시 연결되면 서버 값을 받는다
  useEffect(() => {
    if (sync.reachable && offline) void refresh();
  }, [sync.reachable, offline, refresh]);

  useEffect(() => {
    if (!data || data.pending_jobs === 0 || sync.reachable === false) return;
    const timer = window.setTimeout(() => void refresh(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [data, refresh, sync.reachable]);

  const save = useCallback(
    async (patch: TastingPatch): Promise<boolean> => {
      await saveTasting(id, patch);
      return true;
    },
    [id],
  );

  return { data, pending, gone, fetching, offline, loadError, refresh, save };
}
