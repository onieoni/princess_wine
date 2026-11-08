import { Link } from "react-router";
import { PRICE_BAND_LABELS, formatDate, wineSubtitle, wineTitle, type TastingSummary } from "../api";
import StarRating from "./StarRating";

export default function TastingRow({ tasting }: { tasting: TastingSummary }) {
  const { wine } = tasting;
  return (
    <Link to={`/t/${tasting.id}`} className="row">
      {tasting.thumb_url ? (
        <img className="row-thumb" src={tasting.thumb_url} alt="" loading="lazy" />
      ) : (
        <span className="row-thumb placeholder" aria-hidden="true">
          🍷
        </span>
      )}
      <span className="row-body">
        <span className="row-title">{wineTitle(wine)}</span>
        {wineSubtitle(wine) && <span className="row-sub">{wineSubtitle(wine)}</span>}
        <span className="row-meta">
          {tasting.rating !== null ? <StarRating value={tasting.rating} size="sm" /> : <span className="muted">별점 없음</span>}
          <span className="muted">{formatDate(tasting.tasted_at)}</span>
          {tasting.price_band && <span className="muted">{PRICE_BAND_LABELS[tasting.price_band]}</span>}
        </span>
      </span>
      {tasting.pending_jobs > 0 && <span className="badge busy">정리 중…</span>}
    </Link>
  );
}
