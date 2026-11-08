"""wine source, ai_call lookup/import kinds

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-08 15:00:00

- wine.source: 라벨 인식이 만든 와인(label)인지 직접 입력한 와인(manual)인지.
  이미 있는 와인은 대표 사진이 있으면 라벨 인식으로 만든 것으로 본다.
- ai_call.kind: 매장에서 찾아보기(lookup), 주문내역 분석(import)을 기록할 수 있게 한다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = ("label", "transcribe", "structure")
NEW_KINDS = (*OLD_KINDS, "lookup", "import")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    with op.batch_alter_table('wine', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source', sqlmodel.sql.sqltypes.AutoString(), nullable=False,
                                      server_default='manual'))
        batch_op.create_check_constraint(op.f('ck_wine_source'), f"source IN ({_in(('label', 'manual'))})")
    op.execute("UPDATE wine SET source = 'label' WHERE cover_photo_id IS NOT NULL")

    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ai_call_kind'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ai_call_kind'), f"kind IN ({_in(NEW_KINDS)})")


def downgrade() -> None:
    op.execute(f"DELETE FROM ai_call WHERE kind NOT IN ({_in(OLD_KINDS)})")
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ai_call_kind'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ai_call_kind'), f"kind IN ({_in(OLD_KINDS)})")
    with op.batch_alter_table('wine', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_wine_source'), type_='check')
        batch_op.drop_column('source')
