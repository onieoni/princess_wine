"""마이그레이션을 적용한 DB가 모델 정의와 똑같은지 확인한다 (모델만 바꾸고 마이그레이션을 빠뜨리면 실패)."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlmodel import SQLModel

from app import models  # noqa: F401
from app.db import alembic_config, make_engine, migrate


def test_migrated_schema_matches_models(tmp_path):
    db = tmp_path / "wine.db"
    migrate(f"sqlite:///{db.as_posix()}")
    engine = make_engine(db)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), SQLModel.metadata)
    assert diff == []
    assert set(inspect(engine).get_table_names()) >= {"wine", "tasting", "photo", "voice_memo", "job"}


def test_database_enforces_rating_constraint(tmp_path):
    db = tmp_path / "wine.db"
    migrate(f"sqlite:///{db.as_posix()}")
    engine = make_engine(db)
    with engine.connect() as conn:
        insert = text(
            "INSERT INTO tasting (id, status, tasted_at, rating, aromas, user_edited, created_at, updated_at) "
            "VALUES (:id, 'draft', '2026-11-08 00:00:00', :rating, '[]', '[]', '2026-11-08 00:00:00', '2026-11-08 00:00:00')"
        )
        conn.execute(insert, {"id": "ok", "rating": 4.5})
        try:
            conn.execute(insert, {"id": "bad", "rating": 4.3})
            raised = False
        except Exception:
            raised = True
    assert raised, "DB가 0.5 단위가 아닌 별점을 막아야 함"


def test_price_band_migration_keeps_data_and_constraints(tmp_path):
    """0004는 tasting 테이블을 다시 만든다. 기존 기록과 다른 제약 조건이 그대로 남아야 한다 (맥미니 DB 대비)."""
    db = tmp_path / "wine.db"
    url = f"sqlite:///{db.as_posix()}"
    command.upgrade(alembic_config(url), "0003")
    engine = make_engine(db)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO tasting (id, status, tasted_at, rating, note, aromas, user_edited, created_at, updated_at) "
            "VALUES ('old', 'complete', '2026-11-08 00:00:00', 4.5, '메모', '[\"체리\"]', '[\"rating\"]', "
            "'2026-11-08 00:00:00', '2026-11-08 00:00:00')"
        ))
    engine.dispose()

    migrate(url)
    engine = make_engine(db)
    insert = text(
        "INSERT INTO tasting (id, status, tasted_at, rating, price_band, aromas, user_edited, created_at, updated_at) "
        "VALUES (:id, 'draft', '2026-11-08 00:00:00', :rating, :band, '[]', '[]', '2026-11-08 00:00:00', '2026-11-08 00:00:00')"
    )
    with engine.connect() as conn:
        row = conn.execute(text("SELECT rating, note, aromas, price_band FROM tasting WHERE id = 'old'")).one()
        assert tuple(row) == (4.5, "메모", '["체리"]', None)
        conn.execute(insert, {"id": "ok", "rating": 4.0, "band": "10k_30k"})
        for bad in ({"id": "b1", "rating": 4.0, "band": "20000"}, {"id": "b2", "rating": 4.3, "band": None}):
            try:
                conn.execute(insert, bad)
                raised = False
            except Exception:
                raised = True
            assert raised, f"DB가 막아야 함: {bad}"


def test_migrate_is_repeatable(tmp_path):
    url = f"sqlite:///{(tmp_path / 'wine.db').as_posix()}"
    migrate(url)
    migrate(url)  # 두 번 실행해도 문제없음 (서버가 시작할 때마다 실행)
