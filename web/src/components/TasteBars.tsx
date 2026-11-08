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
  onChange: (field: TasteField, value: number | null) => void;
};

/** 맛 수치 1~5. 칸을 누르면 그 값으로, 같은 칸을 다시 누르면 비운다. */
export default function TasteBars({ values, onChange }: Props) {
  return (
    <div className="bars">
      {FIELDS.map(({ key, label, low, high }) => {
        const value = values[key];
        return (
          <div key={key} className="bar-row">
            <span className="bar-label">{label}</span>
            <div className="bar-cells" role="group" aria-label={`${label} (${low} ~ ${high})`}>
              {[1, 2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  type="button"
                  className={`bar-cell${value !== null && n <= value ? " on" : ""}`}
                  aria-label={`${label} ${n}`}
                  aria-pressed={value === n}
                  onClick={() => onChange(key, value === n ? null : n)}
                />
              ))}
            </div>
            <span className="bar-hint">{value === null ? "–" : value <= 2 ? low : value >= 4 ? high : "보통"}</span>
          </div>
        );
      })}
    </div>
  );
}
