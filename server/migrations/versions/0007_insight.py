"""insight

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-08 19:00:00

취향 분석(3단계 M14):
- insight 테이블 (분석 결과를 날짜별로 남긴다)
- ai_call.kind: 취향 분석(insight)을 기록할 수 있게 한다
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = ("label", "transcribe", "structure", "lookup", "import")
NEW_KINDS = (*OLD_KINDS, "insight")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    op.create_table(
        'insight',
        sa.Column('id', sqlmodel.sql.sqltypes.AutoString(length=36), nullable=False),
        sa.Column('generated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('based_on_count', sa.Integer(), nullable=False),
        sa.Column('provider', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('model', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('content', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_insight')),
    )
    with op.batch_alter_table('insight', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_insight_generated_at'), ['generated_at'], unique=False)

    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ai_call_kind'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ai_call_kind'), f"kind IN ({_in(NEW_KINDS)})")


def downgrade() -> None:
    op.execute(f"DELETE FROM ai_call WHERE kind NOT IN ({_in(OLD_KINDS)})")
    with op.batch_alter_table('ai_call', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_ai_call_kind'), type_='check')
        batch_op.create_check_constraint(op.f('ck_ai_call_kind'), f"kind IN ({_in(OLD_KINDS)})")
    with op.batch_alter_table('insight', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_insight_generated_at'))
    op.drop_table('insight')
