import { useState, type FormEvent } from "react";

type Props = { tags: string[]; onChange: (tags: string[]) => void };

const MAX_TAGS = 12;

export default function AromaTags({ tags, onChange }: Props) {
  const [draft, setDraft] = useState("");

  function add(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim().slice(0, 30);
    if (!text || tags.includes(text) || tags.length >= MAX_TAGS) {
      setDraft("");
      return;
    }
    onChange([...tags, text]);
    setDraft("");
  }

  return (
    <div className="tags">
      {tags.map((tag) => (
        <span key={tag} className="tag">
          {tag}
          <button type="button" aria-label={`${tag} 지우기`} onClick={() => onChange(tags.filter((t) => t !== tag))}>
            ×
          </button>
        </span>
      ))}
      {tags.length < MAX_TAGS && (
        <form onSubmit={add} className="tag-add">
          <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="향 추가" enterKeyHint="done" />
        </form>
      )}
    </div>
  );
}
