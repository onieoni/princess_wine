import { WINE_TYPE_LABELS, type Wine, type WineBrief } from "../api";

/** 와인 이름·생산자·빈티지와 산지·품종·종류·도수 (기록 화면, 와인 상세 화면) */
export default function WineFacts({ brief, wine }: { brief: WineBrief; wine: Wine | null }) {
  const place = [wine?.country, wine?.region].filter(Boolean).join(" · ");
  return (
    <>
      <p className="wine-name">{brief.name || brief.producer || "이름 없는 와인"}</p>
      <p className="wine-sub">
        {[brief.producer !== brief.name ? brief.producer : null, brief.vintage ?? "NV"].filter(Boolean).join(" · ")}
      </p>
      <dl className="facts">
        {place && (
          <>
            <dt>산지</dt>
            <dd>{place}</dd>
          </>
        )}
        {wine && wine.grapes.length > 0 && (
          <>
            <dt>품종</dt>
            <dd>{wine.grapes.join(", ")}</dd>
          </>
        )}
        {brief.type && (
          <>
            <dt>종류</dt>
            <dd>{WINE_TYPE_LABELS[brief.type]}</dd>
          </>
        )}
        {wine?.abv != null && (
          <>
            <dt>도수</dt>
            <dd>{wine.abv}%</dd>
          </>
        )}
      </dl>
    </>
  );
}
