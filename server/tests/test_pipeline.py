"""작업 대기열과 가짜 AI로 돌린 전체 처리 흐름."""

from datetime import timedelta

from sqlmodel import Session, select

from app.models import Job
from app.services.ai_fake import FAKE_TRANSCRIPT
from app.services.jobs import JobRunner, backoff_seconds, enqueue
from app.timeutil import utc_now
from conftest import M4A_BYTES, make_jpeg, new_id


def run_all(runner, limit=20):
    count = 0
    while runner.run_once() and count < limit:
        count += 1
    return count


def put_photo(client, tid, data=None):
    return client.put(f"/api/photos/{new_id()}", data={"tasting_id": tid},
                      files={"file": ("IMG.jpg", data or make_jpeg(800, 600), "image/jpeg")}).json()


def put_voice(client, tid):
    return client.put(f"/api/voice/{new_id()}", data={"tasting_id": tid},
                      files={"file": ("rec.m4a", M4A_BYTES, "audio/mp4")}).json()


def test_full_flow_photo_and_voice(client, runner):
    tid = new_id()
    photo = put_photo(client, tid)
    put_voice(client, tid)
    assert client.get(f"/api/tastings/{tid}").json()["pending_jobs"] == 2

    assert run_all(runner) == 3  # 라벨 인식, 받아쓰기, (받아쓰기 후 생긴) 맛 평가 정리
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["pending_jobs"] == 0
    assert [(j["kind"], j["status"]) for j in detail["jobs"]] == [
        ("label", "done"), ("transcribe", "done"), ("structure", "done"),
    ]
    assert detail["wine"]["name"] == "테스트 와인"
    assert detail["wine"]["vintage"] == 2020
    assert detail["thumb_url"] == photo["thumb_url"]
    assert detail["transcript"] == FAKE_TRANSCRIPT
    assert detail["voice_memos"][0]["transcript"] == FAKE_TRANSCRIPT
    assert (detail["acidity"], detail["tannin"], detail["finish"]) == (4, 2, 4)
    assert detail["aromas"] == ["체리", "바닐라"]
    assert detail["summary"]
    assert detail["rating"] == 4.5  # 말 속 별점 제안
    assert detail["repurchase"] == "yes"
    assert detail["user_edited"] == []

    wine = client.get(f"/api/wines/{detail['wine']['id']}").json()
    assert wine["cover_thumb_url"] == photo["thumb_url"]
    assert [t["id"] for t in wine["tastings"]] == [tid]


def test_user_edits_are_not_overwritten_by_ai(client, runner):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"rating": 3.0, "acidity": 2, "aromas": ["자두"]})
    put_voice(client, tid)
    run_all(runner)
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["rating"] == 3.0
    assert detail["acidity"] == 2
    assert detail["aromas"] == ["자두"]
    assert detail["tannin"] == 2  # 직접 고치지 않은 항목은 AI가 채움
    assert detail["repurchase"] == "yes"


def test_same_label_links_to_existing_wine(client, runner):
    first, second = new_id(), new_id()
    put_photo(client, first)
    run_all(runner)
    put_photo(client, second)
    run_all(runner)
    wine_a = client.get(f"/api/tastings/{first}").json()["wine"]["id"]
    wine_b = client.get(f"/api/tastings/{second}").json()["wine"]["id"]
    assert wine_a == wine_b
    assert len(client.get(f"/api/wines/{wine_a}").json()["tastings"]) == 2


def test_second_voice_memo_restructures_with_combined_transcript(client, runner):
    tid = new_id()
    put_voice(client, tid)
    run_all(runner)
    put_voice(client, tid)
    run_all(runner)
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["transcript"] == f"{FAKE_TRANSCRIPT}\n{FAKE_TRANSCRIPT}"
    assert [j["kind"] for j in detail["jobs"]].count("structure") == 2


def test_failed_job_retries_with_backoff_then_fails(app):
    calls = []

    def broken(session, job):
        calls.append(job.id)
        raise RuntimeError("모델 응답 없음")

    runner = JobRunner(app.state.engine, {"label": broken})
    with Session(app.state.engine) as session:
        from app.db import migrate
        migrate(app.state.settings.db_url)
        enqueue(session, "label", "photo-1", max_attempts=3)
        session.commit()

    far_future = utc_now() + timedelta(days=1)
    assert runner.run_once() is True
    with Session(app.state.engine) as session:
        job = session.exec(select(Job)).one()
        assert (job.status, job.attempts) == ("queued", 1)
        assert "모델 응답 없음" in job.last_error
        assert job.next_run_at > utc_now()
    assert runner.run_once() is False  # 대기 시간 전에는 다시 안 함
    assert runner.run_once(now=far_future) is True
    assert runner.run_once(now=far_future) is True
    with Session(app.state.engine) as session:
        job = session.exec(select(Job)).one()
        assert (job.status, job.attempts) == ("failed", 3)
    assert len(calls) == 3


def test_jobs_without_handler_wait_in_queue(app):
    from app.db import migrate

    migrate(app.state.settings.db_url)
    runner = JobRunner(app.state.engine, {"structure": lambda s, j: None})
    with Session(app.state.engine) as session:
        enqueue(session, "label", "photo-1")
        session.commit()
    assert runner.run_once() is False
    with Session(app.state.engine) as session:
        assert session.exec(select(Job)).one().status == "queued"


def test_enqueue_dedupes_active_jobs_and_recover_requeues(app):
    from app.db import migrate

    migrate(app.state.settings.db_url)
    with Session(app.state.engine) as session:
        a = enqueue(session, "structure", "t1")
        b = enqueue(session, "structure", "t1")
        assert a is b
        session.commit()
        a.status = "running"
        session.commit()
    runner = JobRunner(app.state.engine, {})
    assert runner.recover() == 1
    with Session(app.state.engine) as session:
        assert session.exec(select(Job)).one().status == "queued"


def test_backoff_grows_and_caps():
    assert [backoff_seconds(n) for n in (1, 2, 3, 4)] == [5, 10, 20, 40]
    assert backoff_seconds(20) == 600


def test_worker_thread_processes_jobs(settings):
    import time

    from fastapi.testclient import TestClient

    from app.main import create_app

    settings = settings.model_copy(update={"worker_enabled": True, "job_poll_seconds": 0.05})
    with TestClient(create_app(settings)) as client:
        tid = new_id()
        put_photo(client, tid)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if client.get(f"/api/tastings/{tid}").json()["wine"]:
                break
            time.sleep(0.05)
        assert client.get(f"/api/tastings/{tid}").json()["wine"]["name"] == "테스트 와인"
