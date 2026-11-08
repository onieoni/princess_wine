"""백그라운드 작업 대기열. DB의 job 테이블을 서버 안의 작업자 1개가 차례로 처리한다.

- 처리기가 없는 종류(예: M3 전의 openai 라벨 인식)는 실패시키지 않고 대기열에 남겨 둔다.
- 실패하면 점점 길게 기다렸다가 다시 시도하고, max_attempts를 넘으면 failed가 된다.
- 서버가 처리 도중 꺼져 running으로 남은 작업은 다음 시작 때 queued로 되돌린다.
"""

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.engine import Engine
from sqlmodel import Session, col, select

from ..models import Job
from ..timeutil import utc_now

log = logging.getLogger("wine_diary.jobs")

Handler = Callable[[Session, Job], None]
ACTIVE_STATUSES = ("queued", "running")


def enqueue(session: Session, kind: str, target_id: str, *, max_attempts: int = 5) -> Job:
    """같은 작업이 이미 대기 중이면 새로 만들지 않는다."""
    existing = session.exec(
        select(Job).where(Job.kind == kind, Job.target_id == target_id, col(Job.status).in_(ACTIVE_STATUSES))
    ).first()
    if existing:
        return existing
    job = Job(kind=kind, target_id=target_id, max_attempts=max_attempts)
    session.add(job)
    return job


def backoff_seconds(attempts: int) -> int:
    """5초, 10초, 20초, 40초 … 최대 10분."""
    return min(600, 5 * 2 ** max(0, attempts - 1))


def job_counts(session: Session) -> dict[str, int]:
    rows = session.exec(select(Job.status, func.count()).group_by(Job.status)).all()
    return {status: count for status, count in rows}


class JobRunner:
    def __init__(self, engine: Engine, handlers: dict[str, Handler], poll_seconds: float = 2.0) -> None:
        self.engine = engine
        self.handlers = handlers
        self.poll_seconds = poll_seconds
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # --- 한 번 처리 (테스트에서도 직접 부른다) ---
    def run_once(self, now: datetime | None = None) -> bool:
        """처리할 작업이 있으면 하나 처리하고 True."""
        if not self.handlers:
            return False
        now = now or utc_now()
        with Session(self.engine) as session:
            job = session.exec(
                select(Job)
                .where(
                    Job.status == "queued",
                    col(Job.kind).in_(list(self.handlers)),
                    Job.next_run_at <= now,
                )
                .order_by(col(Job.next_run_at), col(Job.id))
            ).first()
            if job is None:
                return False
            job.status = "running"
            job.updated_at = utc_now()
            session.commit()
            job_id = job.id

        with Session(self.engine) as session:
            job = session.get(Job, job_id)
            assert job is not None
            try:
                self.handlers[job.kind](session, job)
                job.status = "done"
                job.last_error = None
                job.updated_at = utc_now()
                session.commit()
                log.info("작업 완료: %s #%s (%s)", job.kind, job.id, job.target_id)
            except Exception as exc:  # 처리기에서 난 어떤 오류든 기록하고 재시도
                session.rollback()
                job = session.get(Job, job_id)
                assert job is not None
                job.attempts += 1
                job.last_error = f"{type(exc).__name__}: {exc}"[:500]
                job.updated_at = utc_now()
                if job.attempts >= job.max_attempts:
                    job.status = "failed"
                else:
                    job.status = "queued"
                    job.next_run_at = utc_now() + timedelta(seconds=backoff_seconds(job.attempts))
                session.commit()
                log.warning("작업 실패 (%s/%s): %s #%s: %s", job.attempts, job.max_attempts, job.kind, job.id, job.last_error)
        return True

    def recover(self) -> int:
        """비정상 종료로 running에 남은 작업을 다시 대기열로."""
        with Session(self.engine) as session:
            stuck = session.exec(select(Job).where(Job.status == "running")).all()
            for job in stuck:
                job.status = "queued"
                job.updated_at = utc_now()
            session.commit()
            return len(stuck)

    # --- 백그라운드 스레드 ---
    def start(self) -> None:
        recovered = self.recover()
        if recovered:
            log.info("중단된 작업 %s개를 다시 대기열에 넣음", recovered)
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="job-runner", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                worked = self.run_once()
            except Exception:
                log.exception("작업 처리 루프 오류")
                worked = False
            if not worked:
                self._wake.wait(self.poll_seconds)
                self._wake.clear()
