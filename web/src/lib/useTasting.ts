import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, errorMessage, getTasting, putTasting, type TastingDetail, type TastingPatch } from "../api";

const POLL_MS = 1500;

/** 기록 하나를 불러오고, AI 작업(라벨 인식·정리)이 남아 있으면 끝날 때까지 다시 불러온다. */
export function useTasting(id: string) {
  const [data, setData] = useState<TastingDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [saving, setSaving] = useState(0);
  const [saveError, setSaveError] = useState<string | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const refresh = useCallback(async () => {
    try {
      const next = await getTasting(id);
      if (alive.current) {
        setData(next);
        setLoadError(null);
      }
    } catch (err) {
      if (!alive.current) return;
      if (err instanceof ApiError && err.status === 404) setNotFound(true);
      else setLoadError(errorMessage(err));
    }
  }, [id]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!data || data.pending_jobs === 0) return;
    const timer = window.setTimeout(() => void refresh(), POLL_MS);
    return () => window.clearTimeout(timer);
  }, [data, refresh]);

  /** 바꾼 항목만 서버에 저장한다. 실패하면 오류를 보여 주고 서버 값으로 되돌린다. */
  const save = useCallback(
    async (patch: TastingPatch): Promise<boolean> => {
      setSaving((n) => n + 1);
      setSaveError(null);
      try {
        const next = await putTasting(id, patch);
        if (alive.current) setData(next);
        return true;
      } catch (err) {
        if (alive.current) {
          setSaveError(errorMessage(err));
          void refresh();
        }
        return false;
      } finally {
        if (alive.current) setSaving((n) => n - 1);
      }
    },
    [id, refresh],
  );

  return { data, setData, loadError, notFound, refresh, save, saving: saving > 0, saveError, setSaveError };
}
