import { useState } from "react";
import { Link, useNavigate } from "react-router";
import {
  WINE_TYPE_LABELS,
  errorMessage,
  isTransientError,
  parseOrderText,
  wineStatsText,
  wineTitle,
} from "../api";
import { importToCellar, type ImportRow } from "../lib/actions";

/** 주문내역 붙여넣기 → (맥미니가 개인정보를 지우고) AI 분석 → 미리보기에서 고쳐서 셀러에 넣기 */
export default function ImportPage() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [phase, setPhase] = useState<"input" | "parsing" | "preview" | "saving">("input");
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [shop, setShop] = useState("");
  const [date, setDate] = useState("");
  const [redacted, setRedacted] = useState(0);
  const [error, setError] = useState<string | null>(null);

  async function parse() {
    setPhase("parsing");
    setError(null);
    try {
      const preview = await parseOrderText(text);
      setRows(
        preview.items.map((i) => ({
          ...i,
          checked: i.is_wine && !i.already_imported,
          useMatch: i.match?.reason === "exact", // 비슷한 와인은 사용자가 고른다
        })),
      );
      setShop(preview.shop ?? "");
      setDate(preview.ordered_on ?? "");
      setRedacted(preview.redacted);
      setPhase("preview");
    } catch (err) {
      setError(isTransientError(err) ? "맥미니에 연결되어 있어야 분석할 수 있어요. 연결을 확인하고 다시 시도해 주세요." : errorMessage(err));
      setPhase("input");
    }
  }

  async function register() {
    setPhase("saving");
    const count = await importToCellar(rows, shop, date);
    setText(""); // 원문은 남기지 않는다
    navigate("/cellar", { replace: true, state: { imported: count } });
  }

  const update = (index: number, patch: Partial<ImportRow>) =>
    setRows((prev) => prev.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  const chosen = rows.filter((r) => r.checked);
  const bottles = chosen.reduce((sum, r) => sum + Math.max(1, r.quantity), 0);

  return (
    <main className="app">
      <header className="top">
        <Link to="/cellar" className="back">
          ‹ 셀러
        </Link>
        <span className="muted">주문내역 가져오기</span>
      </header>

      {phase === "input" || phase === "parsing" ? (
        <section className="card">
          <h2>🧾 주문내역 붙여넣기</h2>
          <p className="muted small-text">
            온라인몰이나 앱의 주문 상세를 복사해서 붙여넣어 주세요. <b>이름·주소·연락처·카드 정보는 지우고</b> 붙여넣으면 가장 좋아요. 맥미니가 한 번
            더 지운 뒤 AI에 보내고, 붙여넣은 글은 저장하지 않아요.
          </p>
          <textarea
            className="note"
            rows={10}
            maxLength={20000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={"예)\n주문일 2026-11-01\n몬테스 알파 카베르네 소비뇽 2021  2병  58,000원\n와인 오프너  1개  8,000원"}
            disabled={phase === "parsing"}
          />
          {error && <p className="error">{error}</p>}
          <button type="button" className="primary" disabled={!text.trim() || phase === "parsing"} onClick={() => void parse()}>
            {phase === "parsing" ? "분석하는 중…" : "분석하기"}
          </button>
        </section>
      ) : (
        <>
          <section className="card">
            <h2>미리보기</h2>
            {redacted > 0 && <p className="muted small-text">🔒 개인정보로 보이는 곳 {redacted}군데를 지우고 분석했어요.</p>}
            <div className="form-row">
              <label>
                산 곳
                <input type="text" value={shop} onChange={(e) => setShop(e.target.value)} maxLength={100} placeholder="쇼핑몰·매장" />
              </label>
              <label>
                산 날
                <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
              </label>
            </div>
          </section>

          {rows.length === 0 && <p className="empty">주문내역에서 상품을 찾지 못했어요.</p>}
          {rows.map((row, i) => (
            <ImportRowCard key={i} row={row} onChange={(patch) => update(i, patch)} />
          ))}

          <button type="button" className="primary" disabled={chosen.length === 0 || phase === "saving"} onClick={() => void register()}>
            {phase === "saving" ? "넣는 중…" : `${chosen.length}종 ${bottles}병 셀러에 넣기`}
          </button>
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setRows([]);
              setPhase("input");
            }}
          >
            다시 붙여넣기
          </button>
        </>
      )}
    </main>
  );
}

function ImportRowCard({ row, onChange }: { row: ImportRow; onChange: (patch: Partial<ImportRow>) => void }) {
  const num = (v: string) => (v.replace(/[^\d]/g, "") ? Number(v.replace(/[^\d]/g, "")) : null);
  return (
    <section className={`card import-row${row.checked ? "" : " off"}`}>
      <label className="import-check">
        <input type="checkbox" checked={row.checked} onChange={(e) => onChange({ checked: e.target.checked })} />
        <span>
          {row.is_wine ? "셀러에 넣기" : "와인이 아니에요"}
          {row.already_imported && <span className="badge">이미 가져온 항목</span>}
        </span>
      </label>
      <label>
        와인 이름
        <input type="text" value={row.name} maxLength={200} onChange={(e) => onChange({ name: e.target.value })} />
      </label>
      <div className="form-row three">
        <label>
          빈티지
          <input type="text" inputMode="numeric" value={row.vintage ?? ""} placeholder="NV" maxLength={4} onChange={(e) => onChange({ vintage: num(e.target.value) })} />
        </label>
        <label>
          수량
          <input type="text" inputMode="numeric" value={row.quantity} onChange={(e) => onChange({ quantity: num(e.target.value) ?? 1 })} />
        </label>
        <label>
          병당 (원)
          <input type="text" inputMode="numeric" value={row.price_krw ?? ""} onChange={(e) => onChange({ price_krw: num(e.target.value) })} />
        </label>
      </div>
      <p className="muted small-text">
        {[row.producer, row.type ? WINE_TYPE_LABELS[row.type] : null, row.country].filter(Boolean).join(" · ") || "생산자·종류는 넣은 뒤 고칠 수 있어요"}
      </p>
      {row.match && row.is_wine && (
        <div className="import-match">
          <span>
            {row.match.reason === "exact" ? "🍷 마셔 본 와인" : "🤔 비슷한 내 와인"}: <b>{wineTitle(row.match.wine)}</b>
            {row.match.wine.vintage ? ` ${row.match.wine.vintage}` : ""}
            <br />
            <small className="muted">{wineStatsText(row.match.wine)}</small>
          </span>
          <div className="view-toggle" role="group" aria-label="어느 와인으로">
            <button type="button" aria-pressed={row.useMatch} onClick={() => onChange({ useMatch: true })}>
              이 와인으로
            </button>
            <button type="button" aria-pressed={!row.useMatch} onClick={() => onChange({ useMatch: false })}>
              새 와인
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
