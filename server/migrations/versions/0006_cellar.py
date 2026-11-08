"""cellar

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-08 17:00:00

셀러(M11):
- cellar_item 테이블 (가지고 있는 와인, 수량·병당 가격·산 곳·산 날)
- photo.cellar_item_id: 셀러에 넣으려고 찍은 병 사진. photo.tasting_id는 비워도 되고, 둘 중 하나만 채운다
- tasting.cellar_item_id: 셀러에서 '마시기'로 시작한 기록
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'cellar_item',
        sa.Column('id', sqlmodel.sql.sqltypes.AutoString(length=36), nullable=False),
        sa.Column('wine_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('price_krw', sa.Integer(), nullable=True),
        sa.Column('shop', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('purchased_on', sa.Date(), nullable=True),
        sa.Column('memo', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('source', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('import_key', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.CheckConstraint("source IN ('manual', 'photo', 'import')", name=op.f('ck_cellar_item_source')),
        sa.CheckConstraint('quantity >= 0', name=op.f('ck_cellar_item_quantity')),
        sa.CheckConstraint('price_krw IS NULL OR price_krw >= 0', name=op.f('ck_cellar_item_price_krw')),
        sa.ForeignKeyConstraint(['wine_id'], ['wine.id'], name=op.f('fk_cellar_item_wine_id_wine')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_cellar_item')),
    )
    with op.batch_alter_table('cellar_item', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cellar_item_wine_id'), ['wine_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cellar_item_import_key'), ['import_key'], unique=False)

    with op.batch_alter_table('photo', schema=None) as batch_op:
        batch_op.alter_column('tasting_id', existing_type=sqlmodel.sql.sqltypes.AutoString(), nullable=True)
        batch_op.add_column(sa.Column('cellar_item_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_index(batch_op.f('ix_photo_cellar_item_id'), ['cellar_item_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_photo_cellar_item_id_cellar_item'), 'cellar_item',
                                    ['cellar_item_id'], ['id'])
        batch_op.create_check_constraint(batch_op.f('ck_photo_owner'),
                                         '(tasting_id IS NULL) <> (cellar_item_id IS NULL)')

    with op.batch_alter_table('tasting', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cellar_item_id', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        batch_op.create_index(batch_op.f('ix_tasting_cellar_item_id'), ['cellar_item_id'], unique=False)
        batch_op.create_foreign_key(batch_op.f('fk_tasting_cellar_item_id_cellar_item'), 'cellar_item',
                                    ['cellar_item_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('tasting', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_tasting_cellar_item_id_cellar_item'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_tasting_cellar_item_id'))
        batch_op.drop_column('cellar_item_id')
    op.execute("DELETE FROM photo WHERE tasting_id IS NULL")
    with op.batch_alter_table('photo', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('ck_photo_owner'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_photo_cellar_item_id_cellar_item'), type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_photo_cellar_item_id'))
        batch_op.drop_column('cellar_item_id')
        batch_op.alter_column('tasting_id', existing_type=sqlmodel.sql.sqltypes.AutoString(), nullable=False)
    with op.batch_alter_table('cellar_item', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_cellar_item_import_key'))
        batch_op.drop_index(batch_op.f('ix_cellar_item_wine_id'))
    op.drop_table('cellar_item')
