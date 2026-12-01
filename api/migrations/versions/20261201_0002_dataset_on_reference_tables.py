"""dataset on reference tables: catalog_items, tariff_bands, domestic_services

Each scenario ("demo/F2", "bench/S07") has its own catalog and preferential registry, like events.
Existing rows get dataset "demo".

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01 10:06:39.515309
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _add_dataset(table: str) -> None:
    op.add_column(table, sa.Column("dataset", sa.String(length=64), nullable=False, server_default="demo"))
    op.alter_column(table, "dataset", server_default=None)


def upgrade() -> None:
    _add_dataset("catalog_items")
    op.drop_index("ix_catalog_items_sku_valid_from", table_name="catalog_items")
    op.create_index("ix_catalog_items_dataset_sku_valid_from", "catalog_items", ["dataset", "sku", "valid_from"])

    for table, key in (("tariff_bands", "band_id"), ("domestic_services", "service_id")):
        _add_dataset(table)
        op.drop_constraint(f"pk_{table}", table, type_="primary")
        op.create_primary_key(f"pk_{table}", table, ["dataset", key])


def downgrade() -> None:
    for table, key in (("tariff_bands", "band_id"), ("domestic_services", "service_id")):
        op.execute(f"DELETE FROM {table} WHERE dataset <> 'demo'")
        op.drop_constraint(f"pk_{table}", table, type_="primary")
        op.create_primary_key(f"pk_{table}", table, [key])
        op.drop_column(table, "dataset")
    op.drop_index("ix_catalog_items_dataset_sku_valid_from", table_name="catalog_items")
    op.create_index("ix_catalog_items_sku_valid_from", "catalog_items", ["sku", "valid_from"])
    op.drop_column("catalog_items", "dataset")
