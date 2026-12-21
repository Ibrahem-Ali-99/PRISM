"""phase2a fingerprints, ingestion events, extractions

Revision ID: c4e8a1b2d3f4
Revises: 90c101815373
Create Date: 2026-12-19 16:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4e8a1b2d3f4"
down_revision: Union[str, Sequence[str], None] = "90c101815373"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_fingerprints",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "content_sha256", name="uq_fingerprint_tenant_hash"),
    )
    op.create_index(op.f("ix_document_fingerprints_tenant_id"), "document_fingerprints", ["tenant_id"])

    op.create_table(
        "document_ingestion_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("canonical_document_id", sa.UUID(), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["canonical_document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_document_ingestion_events_tenant_id"),
        "document_ingestion_events",
        ["tenant_id"],
    )
    op.create_index(
        op.f("ix_document_ingestion_events_content_sha256"),
        "document_ingestion_events",
        ["content_sha256"],
    )

    op.create_table(
        "document_extractions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("extraction_method", sa.String(length=120), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_document_extractions_tenant_id"), "document_extractions", ["tenant_id"])
    op.create_index(op.f("ix_document_extractions_document_id"), "document_extractions", ["document_id"])

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            """
            SELECT id, tenant_id, content_sha256, created_at
            FROM documents
            WHERE status != 'DUPLICATE'
            """
        )
    ).fetchall()
    seen: set[tuple] = set()
    import uuid as _uuid

    for doc_id, tenant_id, content_sha256, created_at in rows:
        key = (str(tenant_id), content_sha256)
        if key in seen:
            continue
        seen.add(key)
        conn.execute(
            sa.text(
                """
                INSERT INTO document_fingerprints (id, tenant_id, content_sha256, document_id, created_at)
                VALUES (:id, :tenant_id, :content_sha256, :document_id, :created_at)
                """
            ),
            {
                "id": str(_uuid.uuid4()),
                "tenant_id": tenant_id,
                "content_sha256": content_sha256,
                "document_id": doc_id,
                "created_at": created_at,
            },
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_document_extractions_document_id"), table_name="document_extractions")
    op.drop_index(op.f("ix_document_extractions_tenant_id"), table_name="document_extractions")
    op.drop_table("document_extractions")
    op.drop_index(op.f("ix_document_ingestion_events_content_sha256"), table_name="document_ingestion_events")
    op.drop_index(op.f("ix_document_ingestion_events_tenant_id"), table_name="document_ingestion_events")
    op.drop_table("document_ingestion_events")
    op.drop_index(op.f("ix_document_fingerprints_tenant_id"), table_name="document_fingerprints")
    op.drop_table("document_fingerprints")