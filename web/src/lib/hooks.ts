import { useEffect, useState, useSyncExternalStore } from "react";
import { syncStore, type SyncState } from "./sync";

export function useSyncState(): SyncState {
  return useSyncExternalStore(syncStore.subscribe, syncStore.get);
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
