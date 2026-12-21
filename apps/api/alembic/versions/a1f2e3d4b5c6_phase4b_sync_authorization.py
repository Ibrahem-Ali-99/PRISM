"""phase4b sync authorization columns

Revision ID: a1f2e3d4b5c6
Revises: ccb7146383df
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1f2e3d4b5c6"
down_revision: Union[str, Sequence[str], None] = "ccb7146383df"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "erp_sync_operations",
        sa.Column("sync_authorized_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "erp_sync_operations",
        sa.Column("sync_authorized_by_user_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_erp_sync_authorized_by",
        "erp_sync_operations",
        "users",
        ["sync_authorized_by_user_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_erp_sync_authorized_by", "erp_sync_operations", type_="foreignkey")
    op.drop_column("erp_sync_operations", "sync_authorized_by_user_id")
    op.drop_column("erp_sync_operations", "sync_authorized_at")