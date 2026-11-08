import { useEffect, useRef, useState } from "react";

type Props = {
  value: string | null;
  onSave: (value: string | null) => void;
  placeholder?: string;
  maxLength?: number;
};

/** 칸에서 벗어날 때 저장하는 한 줄 입력. 입력 중에는 서버 값으로 덮어쓰지 않는다. */
export default function InlineText({ value, onSave, placeholder, maxLength = 200 }: Props) {
  const [draft, setDraft] = useState(value ?? "");
  const focused = useRef(false);

  useEffect(() => {
    if (!focused.current) setDraft(value ?? "");
  }, [value]);

  function commit() {
    focused.current = false;
    const next = draft.trim() || null;
    if (next !== (value ?? null)) onSave(next);
  }

  return (
    <input
      className="inline-text"
      value={draft}
      maxLength={maxLength}
      placeholder={placeholder}
      onFocus={() => (focused.current = true)}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
      }}
    />
  );
}
