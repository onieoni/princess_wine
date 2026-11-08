"""취향 분석 (3단계 M14). 보낼 글을 만드는 규칙은 services/insights.py."""

import uuid
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import col, select

from ..models import CellarItem, Insight
from ..schemas import InsightContent, InsightItemOut, InsightsPage
from ..services.insights import MIN_RATED, build_records, countable_pairs, rated_count
from ..services.pipeline import traced_call
from ..timeutil import to_utc
from .deps import SessionDep

router = APIRouter(prefix="/api/insights", tags=["insights"])


def insight_out(insight: Insight) -> InsightItemOut:
    return InsightItemOut(
        id=insight.id, generated_at=insight.generated_at, based_on_count=insight.based_on_count,
        model=insight.model, content=InsightContent.model_validate(insight.content),
    )


@router.get("", response_model=InsightsPage)
def list_insights(session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> InsightsPage:
    """지난 분석(최신순)과 지금 분석할 수 있는지 (별점 있는 기록 수)."""
    pairs = countable_pairs(session)
    items = list(session.exec(select(Insight).order_by(col(Insight.generated_at).desc()).limit(limit)).all())
    new_since = 0
    if items:
        since = to_utc(items[0].generated_at)
        new_since = sum(1 for t, _ in pairs if to_utc(t.updated_at) > since)
    return InsightsPage(
        items=[insight_out(i) for i in items], tastings=len(pairs), rated=rated_count(pairs),
        min_rated=MIN_RATED, new_since=new_since,
    )


@router.post("", response_model=InsightItemOut, status_code=201)
def run_insight(request: Request, session: SessionDep) -> InsightItemOut:
    """지금까지의 기록으로 취향 요약·추천을 만들어 저장한다 (10~30초)."""
    analyzer = request.app.state.providers.taste_analyzer
    if analyzer is None:
        raise HTTPException(503, "지금은 취향을 분석할 수 없어요 (맥미니의 AI 설정 확인)")
    pairs = countable_pairs(session)
    rated = rated_count(pairs)
    if rated < MIN_RATED:
        raise HTTPException(422, f"별점 있는 기록이 {MIN_RATED}개 이상이면 분석할 수 있어요 (지금 {rated}개)")
    records = build_records(pairs, list(session.exec(select(CellarItem)).all()))
    insight_id = str(uuid.uuid4())
    try:
        result = traced_call(session, "insight", insight_id, analyzer, lambda: analyzer.analyze_taste(records.text))
    except Exception as exc:
        session.commit()  # 실패도 사용량에 남는다 (traced_call이 따로 기록)
        raise HTTPException(502, "취향을 분석하는 중에 문제가 생겼어요. 다시 시도해 주세요.") from exc
    if not result.summary:
        session.commit()
        raise HTTPException(502, "분석 결과가 비어 있어요. 다시 시도해 주세요.")
    insight = Insight(
        id=insight_id, based_on_count=records.tastings, provider=analyzer.provider_name, model=analyzer.model_name,
        content=asdict(result),
    )
    session.add(insight)
    session.commit()
    session.refresh(insight)
    return insight_out(insight)
