"""시각은 항상 UTC(시간대 정보 포함)로 다루고, API에서는 끝에 Z를 붙인 ISO 형식으로 내보낸다.
(SQLModel의 UTCDateTime 컬럼은 시간대 정보가 없는 값을 거부한다.)"""

from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_utc(dt: datetime) -> datetime:
    """시간대 정보가 없으면 UTC로 간주한다."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def iso_utc(dt: datetime) -> str:
    return to_utc(dt).isoformat(timespec="seconds").replace("+00:00", "Z")
