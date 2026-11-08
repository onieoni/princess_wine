import { useMemo, useState } from "react";
import { wineStatsText, wineSubtitle, wineTitle, type WineListItem } from "../api";
import { searchWines, useWineIndex } from "../lib/wineIndex";

type Props = {
  /** 지금 연결된 와인 (목록에서 뺀다) */
  excludeId?: string | null;
  onPick: (wine: WineListItem) => void;
  onClose: () => void;
};

/** 내 와인에서 고르기: 이름으로 찾아 기록을 그 와인에 연결한다. 오프라인이면 폰에 저장된 목록에서 찾는다. */
export default function WinePicker({ excludeId, onPick, onClose }: Props) {
  const { items, offline, loading } = useWineIndex();
  const [query, setQuery] = useState("");
  const found = useMemo(
    () => searchWines(items, query).filter((w) => w.id !== excludeId).slice(0, 30),
    [items, query, excludeId],
  );

  return (
    <div className="picker">
      <div className="picker-head">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="와인 이름이나 생산자"
          aria-label="내 와인 찾기"
          autoFocus
        />
        <button type="button" className="text-button" onClick={onClose}>
          닫기
        </button>
      </div>
      {offline && <p className="muted small-text">📴 폰에 저장된 목록에서 찾고 있어요.</p>}
      {found.length === 0 ? (
        <p className="muted">{loading && items.length === 0 ? "불러오는 중…" : "맞는 와인이 없어요."}</p>
      ) : (
        <ul className="picker-list">
          {found.map((w) => (
            <li key={w.id}>
              <button type="button" onClick={() => onPick(w)}>
                <span className="row-title">{wineTitle(w)}</span>
                {wineSubtitle(w) && <span className="row-sub">{wineSubtitle(w)}</span>}
                <span className="muted small-text">{wineStatsText(w)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
