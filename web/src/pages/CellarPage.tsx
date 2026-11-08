import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useMemo, useRef, useState, type ChangeEvent, type MouseEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { errorMessage, newId, wineSubtitle, wineTitle } from "../api";
import { createCellarItem, drinkFromCellar } from "../lib/actions";
import { db, type LocalCellarItem } from "../lib/db";
import { useObjectUrl } from "../lib/hooks";
import { shrinkImage } from "../lib/image";
import { refreshCellar } from "../lib/merge";

export function formatKrw(n: number | null | undefined): string | null {
  return n === null || n === undefined ? null : `${n.toLocaleString("ko-KR")}원`;
}

export function formatPurchased(date: string | null): string | null {
  if (!date) return null;
  const [y, m, d] = date.split("-").map(Number);
  return y === new Date().getFullYear() ? `${m}월 ${d}일 구입` : `${y}년 ${m}월 ${d}일 구입`;
}

/** 셀러: 가지고 있는 와인. 병 사진이나 직접 입력으로 넣고, '마시기'로 바로 기록을 시작한다. */
export default function CellarPage() {
  const navigate = useNavigate();
  const imported = (useLocation().state as { imported?: number } | null)?.imported;
  const fileRef = useRef<HTMLInputElement>(null);
  const items = useLiveQuery(() => db.cellar.toArray(), []);
  const photos = useLiveQuery(() => db.photos.toArray(), []);
  const [tab, setTab] = useState<"have" | "past">("have");
  const [sheet, setSheet] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshCellar().catch(() => undefined); // 연결이 없으면 폰에 있는 것만
  }, []);

  const sorted = useMemo(
    () =>
      [...(items ?? [])].sort(
        (a, b) => (b.purchased_on ?? "").localeCompare(a.purchased_on ?? "") || b.created_at.localeCompare(a.created_at),
      ),
    [items],
  );
  const have = sorted.filter((i) => i.quantity > 0);
  const past = sorted.filter((i) => i.quantity === 0);
  const bottles = have.reduce((sum, i) => sum + i.quantity, 0);
  const localThumbs = useMemo(() => {
    const map = new Map<string, { id: string; blob: Blob }>();
    for (const p of photos ?? []) if (p.cellarItemId && !map.has(p.cellarItemId)) map.set(p.cellarItemId, p);
    return map;
  }, [photos]);

  async function addByPhoto(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const id = newId();
    try {
      setBusy("사진을 준비하는 중…");
      await createCellarItem(id, {}, await shrinkImage(file));
      navigate(`/c/${id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  async function addManual() {
    const id = newId();
    await createCellarItem(id, {});
    navigate(`/c/${id}`);
  }

  async function drink(item: LocalCellarItem) {
    navigate(`/t/${await drinkFromCellar(item)}`);
  }

  const list = tab === "have" ? have : past;
  return (
    <main className="app">
      <header className="top">
        <h1>셀러</h1>
        <span className="muted">{bottles > 0 ? `${have.length}종 · ${bottles}병` : ""}</span>
      </header>

      {error && <p className="error">{error}</p>}
      {imported ? <p className="history-main">🧾 주문내역에서 {imported}종을 셀러에 넣었어요.</p> : null}

      <div className="section-head">
        <div className="view-toggle" role="group" aria-label="셀러 보기">
          <button type="button" aria-pressed={tab === "have"} onClick={() => setTab("have")}>
            가진 와인 {have.length}
          </button>
          <button type="button" aria-pressed={tab === "past"} onClick={() => setTab("past")}>
            다 마신 와인 {past.length}
          </button>
        </div>
        <button type="button" className="secondary small" onClick={() => setSheet(true)}>
          + 넣기
        </button>
      </div>

      {items && list.length === 0 && (
        <p className="empty">
          {tab === "have" ? (
            <>
              셀러가 비어 있어요.
              <br />
              <b>+ 넣기</b>로 산 와인의 병을 찍어 넣어 보세요.
            </>
          ) : (
            "다 마신 와인이 아직 없어요."
          )}
        </p>
      )}

      <div className="list">
        {list.map((item) => (
          <CellarRow key={item.id} item={item} localThumb={localThumbs.get(item.id)} onDrink={() => void drink(item)} />
        ))}
      </div>

      <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => void addByPhoto(e)} />
      {sheet && (
        <div className="sheet-backdrop" onClick={() => setSheet(false)}>
          <div className="sheet" role="dialog" aria-label="셀러에 넣기" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setSheet(false);
                fileRef.current?.click();
              }}
            >
              📷 병 사진으로 넣기
            </button>
            <button type="button" className="secondary sheet-option" onClick={() => navigate("/cellar/import")}>
              🧾 주문내역 붙여넣기
              <small>온라인몰 주문 상세를 붙여넣으면 AI가 와인별로 나눠요</small>
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setSheet(false);
                void addManual();
              }}
            >
              직접 입력해서 넣기
            </button>
            <button type="button" className="text-button" onClick={() => setSheet(false)}>
              취소
            </button>
          </div>
        </div>
      )}

      {busy && (
        <div className="overlay" role="status">
          <span className="spinner" aria-hidden="true" />
          {busy}
        </div>
      )}
    </main>
  );
}

function CellarRow({
  item,
  localThumb,
  onDrink,
}: {
  item: LocalCellarItem;
  localThumb?: { id: string; blob: Blob };
  onDrink: () => void;
}) {
  const localUrl = useObjectUrl(localThumb?.blob, localThumb?.id);
  const thumb = item.thumb_url ?? localUrl;
  const reading = !item.wine && (item.pending_jobs > 0 || Boolean(localThumb));
  const meta = [`${item.quantity}병`, formatKrw(item.price_krw) && `병당 ${formatKrw(item.price_krw)}`, item.shop, formatPurchased(item.purchased_on)]
    .filter(Boolean)
    .join(" · ");
  function drink(e: MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    onDrink();
  }
  return (
    <Link to={`/c/${item.id}`} className="row">
      {thumb ? (
        <img className="row-thumb" src={thumb} alt="" loading="lazy" />
      ) : (
        <span className="row-thumb placeholder" aria-hidden="true">
          🍾
        </span>
      )}
      <span className="row-body">
        <span className="row-title">{reading ? "라벨을 읽는 중…" : wineTitle(item.wine)}</span>
        {wineSubtitle(item.wine) && <span className="row-sub">{wineSubtitle(item.wine)}</span>}
        <span className="row-meta muted">{meta}</span>
      </span>
      {item.quantity > 0 && (
        <button type="button" className="secondary small" onClick={drink}>
          마시기
        </button>
      )}
    </Link>
  );
}
