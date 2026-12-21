"""drop_document_hash_unique

Revision ID: 90c101815373
Revises: 2fb4a0fbdd33
Create Date: 2026-12-19 15:09:23.508831

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '90c101815373'
down_revision: Union[str, Sequence[str], None] = '2fb4a0fbdd33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_document_tenant_hash", "documents", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint(
        "uq_document_tenant_hash",
        "documents",
        ["tenant_id", "content_sha256"],
    )