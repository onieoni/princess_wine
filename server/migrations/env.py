from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, make_url, pool
from sqlmodel import SQLModel

from app import models  # noqa: F401  테이블 정의를 메타데이터에 등록
from app.config import get_settings

config = context.config
target_metadata = SQLModel.metadata
db_url = config.get_main_option("sqlalchemy.url") or get_settings().db_url

# SQLite 파일이 들어갈 폴더가 없으면 만든다 (alembic 명령을 직접 실행할 때)
_db_file = make_url(db_url).database
if db_url.startswith("sqlite") and _db_file and _db_file != ":memory:":
    Path(_db_file).parent.mkdir(parents=True, exist_ok=True)


def run_migrations_offline() -> None:
    context.configure(
        url=db_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(db_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        # SQLite는 ALTER TABLE이 제한적이라 batch 모드로 테이블을 다시 만든다
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
