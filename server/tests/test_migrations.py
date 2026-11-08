"""마이그레이션을 적용한 DB가 모델 정의와 똑같은지 확인한다 (모델만 바꾸고 마이그레이션을 빠뜨리면 실패)."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlmodel import SQLModel

from app import models  # noqa: F401
from app.db import make_engine, migrate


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


def test_migrate_is_repeatable(tmp_path):
    url = f"sqlite:///{(tmp_path / 'wine.db').as_posix()}"
    migrate(url)
    migrate(url)  # 두 번 실행해도 문제없음 (서버가 시작할 때마다 실행)
