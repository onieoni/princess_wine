import type { TasteField } from "../api";

const FIELDS: { key: TasteField; label: string; low: string; high: string }[] = [
  { key: "sweetness", label: "당도", low: "드라이", high: "달콤" },
  { key: "acidity", label: "산도", low: "낮음", high: "높음" },
  { key: "tannin", label: "타닌", low: "부드러움", high: "강함" },
  { key: "body", label: "바디", low: "가벼움", high: "묵직함" },
  { key: "finish", label: "여운", low: "짧음", high: "긺" },
];

type Props = {
  values: Record<TasteField, number | null>;
  /** 없으면 보기 전용 (와인 상세의 평균 맛 프로필) */
  onChange?: (field: TasteField, value: number | null) => void;
};

/** 맛 수치 1~5. 칸을 누르면 그 값으로, 같은 칸을 다시 누르면 비운다. */
export default function TasteBars({ values, onChange }: Props) {
  return (
    <div className={`bars${onChange ? "" : " readonly"}`}>
      {FIELDS.map(({ key, label, low, high }) => {
        const value = values[key];
        const filled = (n: number) => `bar-cell${value !== null && n <= value ? " on" : ""}`;
        return (
          <div key={key} className="bar-row">
            <span className="bar-label">{label}</span>
            <div
              className="bar-cells"
              role={onChange ? "group" : "img"}
              aria-label={onChange ? `${label} (${low} ~ ${high})` : `${label} ${value ?? "없음"}`}
            >
              {[1, 2, 3, 4, 5].map((n) =>
                onChange ? (
                  <button
                    key={n}
                    type="button"
                    className={filled(n)}
                    aria-label={`${label} ${n}`}
                    aria-pressed={value === n}
                    onClick={() => onChange(key, value === n ? null : n)}
                  />
                ) : (
                  <span key={n} className={filled(n)} />
                ),
              )}
            </div>
            <span className="bar-hint">{value === null ? "–" : value <= 2 ? low : value >= 4 ? high : "보통"}</span>
          </div>
        );
      })}
    </div>
  );
}
