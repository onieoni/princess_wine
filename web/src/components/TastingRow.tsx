import { Link } from "react-router";
import { PRICE_BAND_LABELS, formatDate, wineSubtitle, wineTitle, type TastingSummary } from "../api";
import { useObjectUrl } from "../lib/hooks";
import StarRating from "./StarRating";

type Props = {
  tasting: TastingSummary;
  /** 아직 서버에 올라가지 않은 사진 (폰에 있는 것) */
  localThumb?: { id: string; blob: Blob };
  /** 작성 중 표시 (검색 결과처럼 완료한 기록과 섞여 있을 때) */
  showDraft?: boolean;
};

export default function TastingRow({ tasting, localThumb, showDraft = false }: Props) {
  const { wine } = tasting;
  const localUrl = useObjectUrl(localThumb?.blob, localThumb?.id);
  const thumb = tasting.thumb_url ?? localUrl;
  return (
    <Link to={`/t/${tasting.id}`} className="row">
      {thumb ? (
        <img className="row-thumb" src={thumb} alt="" loading="lazy" />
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
          {tasting.status === "draft" && showDraft && <span className="badge">작성 중</span>}
        </span>
      </span>
      {tasting.pending_jobs > 0 && <span className="badge busy">정리 중…</span>}
    </Link>
  );
}
