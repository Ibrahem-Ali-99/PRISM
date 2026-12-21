"""phase3a catalog and entity matching

Revision ID: d1e2f3a4b5c6
Revises: c4e8a1b2d3f4
Create Date: 2026-12-20 10:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "c4e8a1b2d3f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE TYPE catalog_sync_status AS ENUM ('pending','running','succeeded','failed')")
    op.execute(
        "CREATE TYPE match_resolution_status AS ENUM ('confident','ambiguous','unmatched','conflict','out_of_catalog','manual')"
    )

    op.create_table(
        "catalog_sync_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM("pending", "running", "succeeded", "failed", name="catalog_sync_status", create_type=False),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_seen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_upserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_catalog_sync_runs_tenant_id"), "catalog_sync_runs", ["tenant_id"])

    op.create_table(
        "catalog_units",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("erp_external_id", sa.String(length=200), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_catalog_unit_tenant_code"),
    )
    op.create_index(op.f("ix_catalog_units_tenant_id"), "catalog_units", ["tenant_id"])

    op.create_table(
        "catalog_suppliers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("normalized_name", sa.String(length=500), nullable=False),
        sa.Column("erp_external_id", sa.String(length=200), nullable=True),
        sa.Column("erp_freshness_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extra", postgresql.JSONB(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "erp_external_id", name="uq_supplier_tenant_erp"),
    )
    op.create_index(op.f("ix_catalog_suppliers_tenant_id"), "catalog_suppliers", ["tenant_id"])
    op.create_index(op.f("ix_catalog_suppliers_normalized_name"), "catalog_suppliers", ["normalized_name"])

    op.create_table(
        "catalog_customers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("normalized_name", sa.String(length=500), nullable=False),
        sa.Column("erp_external_id", sa.String(length=200), nullable=True),
        sa.Column("erp_freshness_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extra", postgresql.JSONB(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "erp_external_id", name="uq_customer_tenant_erp"),
    )
    op.create_index(op.f("ix_catalog_customers_tenant_id"), "catalog_customers", ["tenant_id"])
    op.create_index(op.f("ix_catalog_customers_normalized_name"), "catalog_customers", ["normalized_name"])

    op.create_table(
        "catalog_products",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=True),
        sa.Column("normalized_sku", sa.String(length=120), nullable=True),
        sa.Column("mpn", sa.String(length=200), nullable=True),
        sa.Column("normalized_mpn", sa.String(length=200), nullable=True),
        sa.Column("uom_code", sa.String(length=40), nullable=True),
        sa.Column("specs", postgresql.JSONB(), nullable=True),
        sa.Column("embedding", postgresql.JSONB(), nullable=True),
        sa.Column("erp_external_id", sa.String(length=200), nullable=True),
        sa.Column("erp_freshness_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "erp_external_id", name="uq_product_tenant_erp"),
    )
    op.create_index(op.f("ix_catalog_products_tenant_id"), "catalog_products", ["tenant_id"])
    op.create_index(op.f("ix_catalog_products_sku"), "catalog_products", ["sku"])
    op.create_index(op.f("ix_catalog_products_normalized_sku"), "catalog_products", ["normalized_sku"])

    op.create_table(
        "catalog_product_aliases",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("alias_text", sa.String(length=500), nullable=False),
        sa.Column("normalized_alias", sa.String(length=500), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["catalog_products.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_catalog_product_aliases_tenant_id"), "catalog_product_aliases", ["tenant_id"])
    op.create_index(op.f("ix_catalog_product_aliases_product_id"), "catalog_product_aliases", ["product_id"])

    op.create_table(
        "catalog_supplier_product_ids",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("supplier_id", sa.UUID(), nullable=False),
        sa.Column("product_id", sa.UUID(), nullable=False),
        sa.Column("supplier_sku", sa.String(length=200), nullable=False),
        sa.Column("normalized_supplier_sku", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["catalog_products.id"]),
        sa.ForeignKeyConstraint(["supplier_id"], ["catalog_suppliers.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "supplier_id", "supplier_sku", name="uq_supplier_product_sku"),
    )
    op.create_index(
        op.f("ix_catalog_supplier_product_ids_tenant_id"), "catalog_supplier_product_ids", ["tenant_id"]
    )

    op.create_table(
        "document_entity_matches",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "confident",
                "ambiguous",
                "unmatched",
                "conflict",
                "out_of_catalog",
                "manual",
                name="match_resolution_status",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("selected_supplier_id", sa.UUID(), nullable=True),
        sa.Column("selected_product_id", sa.UUID(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("auto_matched", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["selected_product_id"], ["catalog_products.id"]),
        sa.ForeignKeyConstraint(["selected_supplier_id"], ["catalog_suppliers.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_document_entity_matches_tenant_id"), "document_entity_matches", ["tenant_id"])
    op.create_index(op.f("ix_document_entity_matches_document_id"), "document_entity_matches", ["document_id"])


def downgrade() -> None:
    op.drop_table("document_entity_matches")
    op.drop_table("catalog_supplier_product_ids")
    op.drop_table("catalog_product_aliases")
    op.drop_table("catalog_products")
    op.drop_table("catalog_customers")
    op.drop_table("catalog_suppliers")
    op.drop_table("catalog_units")
    op.drop_table("catalog_sync_runs")
    op.execute("DROP TYPE match_resolution_status")
    op.execute("DROP TYPE catalog_sync_status")