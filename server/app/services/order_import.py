"""주문내역 가져오기 (M12): AI에 보내기 전에 개인정보를 지우고, 같은 주문을 알아보는 열쇠를 만든다.

회사 규칙(개인정보를 프롬프트에 넣지 않음)에 따라 서버가 먼저 지운다:
- 이름·연락처·주소·배송지·카드·계좌·주문번호·아이디 같은 항목 이름이 있는 줄은 통째로 뺀다
- 줄 안의 전화번호, 이메일, 카드번호, 주민등록번호, 'OO시 OO구' 꼴 주소, 'OOO님', 주문번호는 가린다
원문은 저장하지 않는다.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date

from .matching import compact

MAX_CHARS = 8000  # 붙여넣은 글이 너무 길면 앞부분만 (주문 몇 건이면 충분)

_LABELS = (
    r"받는\s*(분|사람|이)|받으실\s*분|수령인|수령자|수취인|픽업자|주문자|주문인|주문하신\s*분|보내는\s*(분|사람|이)|구매자|성함|이름|고객명"
    r"|연락처|휴대\s*폰|핸드폰|휴대\s*전화|전화\s*번호|전화|주소|배송지|배송\s*주소|우편\s*번호"
    r"|이메일|e-?mail|카드|결제\s*(수단|정보|카드|방법)|계좌|입금자|예금주|주문\s*번호|회원\s*(번호|아이디|id)|아이디"
    r"|배송\s*(메모|요청\s*사항|요청)|요청\s*사항|공동\s*현관|출입\s*번호"
)
# 1) 줄 어디든 '항목이름:' 꼴  2) 줄 맨 앞이 항목이름 (쇼핑몰마다 '받는사람 홍길동'처럼 쌍점 없이 쓰기도 한다)
_LABEL_LINE = re.compile(
    rf"(^|[\s·•\-\[\(/|])({_LABELS})\s*[\]\)]?\s*[:：]|^\s*[\[\(·•\-]?\s*({_LABELS})(\s|[\]\)]|$)",
    re.IGNORECASE,
)

_MASKS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[이메일]"),
    (re.compile(r"(?<!\d)\d{6}-[1-4*][\d*]{6}(?!\d)"), "[주민번호]"),
    (re.compile(r"(?<!\d)\d{4}[-\s][\d*]{4}[-\s][\d*]{4}[-\s][\d*]{3,4}(?!\d)"), "[카드번호]"),
    (re.compile(r"(?<![\d,])0\d{1,2}[-.\s]?[\d*]{3,4}[-.\s]?[\d*]{4}(?![\d,])"), "[전화번호]"),
    # 주소는 보통 '주소/배송지' 줄(통째로 뺌)이나 시·도로 시작한다. '…로 12'만 보고 가리면 '메를로 2022'까지 가려서 쓰지 않는다
    (re.compile(r"[가-힣]+(특별시|광역시|특별자치시|특별자치도|도|시)\s+[가-힣]+(구|군|시)\b[^\n]*"), "[주소]"),
    (re.compile(r"[가-힣]{2,4}\s?(고객)?님"), "[이름]님"),
    (re.compile(r"(주문\s*번호)\s*[:：]?\s*[A-Za-z0-9\-_]+"), r"\1 [가림]"),
]


@dataclass
class Redacted:
    text: str
    removed: int  # 지운 줄 + 가린 곳 수


def redact(text: str) -> Redacted:
    removed = 0
    lines: list[str] = []
    for line in text[:MAX_CHARS].splitlines():
        if _LABEL_LINE.search(line):
            removed += 1
            continue
        for pattern, mask in _MASKS:
            line, n = pattern.subn(mask, line)
            removed += n
        lines.append(line)
    return Redacted(text="\n".join(lines).strip(), removed=removed)


def import_key(shop: str | None, ordered_on: date | None, name: str, vintage: int | None,
               quantity: int, price: int | None) -> str:
    """같은 주문 항목을 알아보는 열쇠 (산 곳·주문일·이름·빈티지·수량·가격이 같으면 같은 것)."""
    raw = "|".join([compact(shop), ordered_on.isoformat() if ordered_on else "", compact(name),
                    str(vintage or ""), str(quantity), str(price or "")])
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
