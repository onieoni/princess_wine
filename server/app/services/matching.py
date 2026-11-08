"""같은 와인 찾기: 생산자·이름·빈티지를 정규화해서 비교한다."""

import re
import unicodedata


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    # 악센트 제거(Château → chateau). 한글은 다시 합쳐서 그대로 둔다.
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    text = unicodedata.normalize("NFKC", stripped).casefold()
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


def match_key(producer: str | None, name: str | None, vintage: int | None) -> str | None:
    """이름이 없으면 비교할 수 없으므로 None."""
    normalized_name = normalize_text(name)
    if not normalized_name:
        return None
    return f"{normalize_text(producer)}|{normalized_name}|{vintage if vintage is not None else 'nv'}"
