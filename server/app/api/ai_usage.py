"""AI 사용량: 종류·모델별 호출 수, 토큰, 평균 시간, 실패 수, 예상 비용(가격을 설정했을 때)."""

from datetime import timedelta

from fastapi import APIRouter, Query
from sqlalchemy import case, func
from sqlmodel import col, select

from ..models import AiCall
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep

router = APIRouter(tags=["ai"])


@router.get("/api/ai-usage")
def ai_usage(session: SessionDep, settings: SettingsDep, days: int = Query(30, ge=1, le=3650)) -> dict:
    since = utc_now() - timedelta(days=days)
    rows = session.exec(
        select(
            AiCall.kind, AiCall.provider, AiCall.model,
            func.count(),
            func.coalesce(func.sum(AiCall.input_tokens), 0),
            func.coalesce(func.sum(AiCall.output_tokens), 0),
            func.avg(AiCall.duration_ms),
            func.sum(case((col(AiCall.ok).is_(False), 1), else_=0)),
        )
        .where(AiCall.created_at >= since)
        .group_by(AiCall.kind, AiCall.provider, AiCall.model)
        .order_by(AiCall.kind, AiCall.model)
    ).all()

    price_in, price_out = settings.openai_price_input_per_1m, settings.openai_price_output_per_1m
    items, total = [], 0.0
    for kind, provider, model, calls, tokens_in, tokens_out, avg_ms, failed in rows:
        cost = None
        if provider == "openai" and price_in is not None and price_out is not None:
            cost = round((tokens_in * price_in + tokens_out * price_out) / 1_000_000, 4)
            total += cost
        items.append({
            "kind": kind, "provider": provider, "model": model, "calls": calls, "failed": failed,
            "input_tokens": tokens_in, "output_tokens": tokens_out,
            "avg_seconds": round((avg_ms or 0) / 1000, 2), "est_usd": cost,
        })
    priced = price_in is not None and price_out is not None
    return {"days": days, "items": items, "total_est_usd": round(total, 4) if priced else None}
