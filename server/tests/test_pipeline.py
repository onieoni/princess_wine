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
    assert detail["price_band"] == "10k_30k"  # 말 속 가격 제안
    assert detail["user_edited"] == []

    wine = client.get(f"/api/wines/{detail['wine']['id']}").json()
    assert wine["cover_thumb_url"] == photo["thumb_url"]
    assert [t["id"] for t in wine["tastings"]] == [tid]


def test_user_edits_are_not_overwritten_by_ai(client, runner):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"rating": 3.0, "acidity": 2, "aromas": ["자두"], "price_band": "30k_50k"})
    put_voice(client, tid)
    run_all(runner)
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["rating"] == 3.0
    assert detail["acidity"] == 2
    assert detail["aromas"] == ["자두"]
    assert detail["price_band"] == "30k_50k"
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


def test_ai_calls_are_logged_and_summarized(client, runner, app):
    tid = new_id()
    put_photo(client, tid)
    put_voice(client, tid)
    run_all(runner)
    usage = client.get("/api/ai-usage").json()
    kinds = sorted((item["kind"], item["calls"], item["failed"]) for item in usage["items"])
    assert kinds == [("label", 1, 0), ("structure", 1, 0), ("transcribe", 1, 0)]
    assert usage["total_est_usd"] is None  # 가격을 설정하지 않음


def test_failed_ai_call_is_logged_even_though_job_rolls_back(app, client):
    from app.models import AiCall
    from app.services.pipeline import handle_label

    class BrokenReader:
        provider_name = "openai"
        model_name = "gpt-test"

        def read_label(self, path):
            raise TimeoutError("응답 시간 초과")

    runner = JobRunner(app.state.engine, {
        "label": lambda s, j: handle_label(s, j, reader=BrokenReader(), settings=app.state.settings)
    })
    put_photo(client, new_id())
    assert runner.run_once() is True
    with Session(app.state.engine) as session:
        call = session.exec(select(AiCall)).one()
        assert (call.ok, call.provider, call.model) == (False, "openai", "gpt-test")
        assert "응답 시간 초과" in call.error


def test_ai_usage_estimates_cost_when_prices_set(settings):
    from fastapi.testclient import TestClient
    from sqlmodel import Session as S

    from app.main import create_app
    from app.models import AiCall

    settings = settings.model_copy(update={"openai_price_input_per_1m": 1.0, "openai_price_output_per_1m": 4.0})
    app = create_app(settings)
    with TestClient(app) as client:
        with S(app.state.engine) as session:
            session.add(AiCall(kind="label", target_id="p", provider="openai", model="gpt-test",
                               input_tokens=1_000_000, output_tokens=500_000, duration_ms=2000))
            session.add(AiCall(kind="transcribe", target_id="v", provider="mlx", model="whisper", duration_ms=5000))
            session.commit()
        usage = client.get("/api/ai-usage").json()
    label = next(i for i in usage["items"] if i["kind"] == "label")
    assert label["est_usd"] == 3.0  # 1M × $1 + 0.5M × $4
    assert label["avg_seconds"] == 2.0
    assert next(i for i in usage["items"] if i["kind"] == "transcribe")["est_usd"] is None
    assert usage["total_est_usd"] == 3.0


# --- 직접 쓴 맛 메모 ---
class CapturingStructurer:
    """정리에 넘어온 글을 기록하는 가짜 정리기."""

    provider_name = "fake"
    model_name = "capture"

    def __init__(self):
        self.texts = []

    def structure(self, transcript, wine):
        from app.services.ai import CallInfo, TasteProfile

        self.texts.append(transcript)
        return TasteProfile(acidity=3, aromas=["메모"], summary="메모로 정리"), CallInfo("fake", "capture")


def test_note_triggers_structuring(client, runner):
    tid = new_id()
    res = client.put(f"/api/tastings/{tid}", json={"note": "  체리 향, 산도 높음. 4점 반  "})
    body = res.json()
    assert body["note"] == "체리 향, 산도 높음. 4점 반"
    assert [(j["kind"], j["status"]) for j in body["jobs"]] == [("structure", "queued")]
    assert body["user_edited"] == []  # 메모는 AI가 덮어쓰는 항목이 아님
    run_all(runner)
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["acidity"] == 4 and detail["rating"] == 4.5  # 가짜 정리기 결과
    assert detail["pending_jobs"] == 0


def test_same_or_empty_note_does_not_requeue(client, runner):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"note": "체리 향"})
    run_all(runner)
    again = client.put(f"/api/tastings/{tid}", json={"note": "체리 향", "rating": 3}).json()
    assert [j["kind"] for j in again["jobs"]] == ["structure"]  # 메모가 같으면 다시 정리하지 않음
    blank = client.put(f"/api/tastings/{new_id()}", json={"note": "   "}).json()
    assert blank["note"] is None and blank["jobs"] == []


def test_changed_note_restructures_with_note_and_transcript(app, client):
    from app.services.pipeline import handle_structure, handle_transcribe
    from app.services.ai_fake import FakeTranscriber

    capture = CapturingStructurer()
    runner = JobRunner(app.state.engine, {
        "structure": lambda s, j: handle_structure(s, j, structurer=capture),
        "transcribe": lambda s, j: handle_transcribe(s, j, transcriber=FakeTranscriber(), settings=app.state.settings),
    })
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"note": "첫 메모"})
    put_voice(client, tid)
    run_all(runner)
    client.put(f"/api/tastings/{tid}", json={"note": "고친 메모", "acidity": 5})
    run_all(runner)
    assert capture.texts[-1] == f"고친 메모\n{FAKE_TRANSCRIPT}"
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["acidity"] == 5  # 직접 고친 산도는 유지
    assert detail["aromas"] == ["메모"]
