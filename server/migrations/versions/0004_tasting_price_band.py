"""tasting price band

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-08 12:50:00

이번 병의 가격대(1만원 미만, 1~2만원대, ...)를 기록한다.
SQLite는 CHECK 제약을 나중에 더할 수 없어서 batch 모드로 tasting 테이블을 다시 만든다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICE_BANDS = ("under_10k", "10k_30k", "30k_50k", "50k_100k", "over_100k")


def upgrade() -> None:
    listed = ", ".join(f"'{v}'" for v in PRICE_BANDS)
    with op.batch_alter_table('tasting', schema=None) as batch_op:
        batch_op.add_column(sa.Column('price_band', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_check_constraint(
            op.f('ck_tasting_price_band'), f"price_band IS NULL OR price_band IN ({listed})"
        )


def downgrade() -> None:
    with op.batch_alter_table('tasting', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_tasting_price_band'), type_='check')
        batch_op.drop_column('price_band')
