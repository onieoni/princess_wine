import { useEffect, useState, useSyncExternalStore, type RefObject } from "react";
import { syncStore, type SyncState } from "./sync";

export function useSyncState(): SyncState {
  return useSyncExternalStore(syncStore.subscribe, syncStore.get);
}

/** 요소의 실제 너비 (그래프를 화면 폭에 맞춰 그리려고) */
export function useElementWidth(ref: RefObject<HTMLElement | null>, fallback = 320): number {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.clientWidth || fallback);
    const observer = new ResizeObserver((entries) => {
      const w = Math.round(entries[0]?.contentRect.width ?? 0);
      if (w > 0) setWidth(w);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref, fallback]);
  return width;
}

/** 폰에 있는 사진(Blob)을 화면에 보여 줄 주소. key가 바뀔 때만 새로 만든다. */
export function useObjectUrl(blob: Blob | null | undefined, key: string | null | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob || !key) {
      setUrl(null);
      return;
    }
    const next = URL.createObjectURL(blob);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return url;
}
