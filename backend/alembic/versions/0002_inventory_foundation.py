"""Add inventory positions, replenishment policies, and movement audit history.

Revision ID: 0002_inventory_foundation
Revises: 0001_data_foundation
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_inventory_foundation"
down_revision = "0001_data_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_key", sa.String(length=255), nullable=False),
        sa.Column("product", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=180), nullable=False),
        sa.Column("on_hand_quantity", sa.Float(), nullable=True),
        sa.Column("reserved_quantity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("on_order_quantity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unit_cost", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=24), nullable=False, server_default="imported"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("dataset_id", "product_key", name="uq_inventory_dataset_product"),
    )
    op.create_index("ix_inventory_dataset_category", "inventory_items", ["dataset_id", "category"])
    op.create_index("ix_inventory_dataset_product", "inventory_items", ["dataset_id", "product"])

    op.create_table(
        "inventory_policies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_key", sa.String(length=255), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("service_level", sa.Float(), nullable=False, server_default="0.95"),
        sa.Column("review_period_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("dataset_id", "product_key", name="uq_inventory_policy_dataset_product"),
    )
    op.create_index("ix_inventory_policy_dataset", "inventory_policies", ["dataset_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_key", sa.String(length=255), nullable=False),
        sa.Column("movement_type", sa.String(length=24), nullable=False),
        sa.Column("quantity_delta", sa.Float(), nullable=False),
        sa.Column("quantity_before", sa.Float(), nullable=False),
        sa.Column("quantity_after", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_inventory_movement_item_date", "inventory_movements",
        ["dataset_id", "product_key", "created_at"],
    )

    # Backfill one stock position per product from the latest known inventory
    # value in pre-existing sales rows. Products with no stock values remain NULL.
    op.execute(sa.text("""
        WITH latest_product AS (
            SELECT DISTINCT ON (dataset_id, COALESCE(NULLIF(product_id, ''), product))
                dataset_id,
                COALESCE(NULLIF(product_id, ''), product) AS product_key,
                product,
                category
            FROM sales_records
            ORDER BY dataset_id, COALESCE(NULLIF(product_id, ''), product), transaction_date DESC, id DESC
        ),
        latest_stock AS (
            SELECT DISTINCT ON (dataset_id, COALESCE(NULLIF(product_id, ''), product))
                dataset_id,
                COALESCE(NULLIF(product_id, ''), product) AS product_key,
                current_stock
            FROM sales_records
            WHERE current_stock IS NOT NULL
            ORDER BY dataset_id, COALESCE(NULLIF(product_id, ''), product), transaction_date DESC, id DESC
        ),
        latest_cost AS (
            SELECT DISTINCT ON (dataset_id, COALESCE(NULLIF(product_id, ''), product))
                dataset_id,
                COALESCE(NULLIF(product_id, ''), product) AS product_key,
                unit_cost
            FROM sales_records
            WHERE unit_cost IS NOT NULL
            ORDER BY dataset_id, COALESCE(NULLIF(product_id, ''), product), transaction_date DESC, id DESC
        )
        INSERT INTO inventory_items
            (dataset_id, product_key, product, category, on_hand_quantity,
             reserved_quantity, on_order_quantity, unit_cost, source, updated_at)
        SELECT lp.dataset_id, lp.product_key, lp.product, lp.category,
               ls.current_stock, 0, 0, lc.unit_cost, 'imported', NOW()
        FROM latest_product lp
        LEFT JOIN latest_stock ls
          ON ls.dataset_id = lp.dataset_id AND ls.product_key = lp.product_key
        LEFT JOIN latest_cost lc
          ON lc.dataset_id = lp.dataset_id AND lc.product_key = lp.product_key
    """))

    op.execute(sa.text("""
        INSERT INTO inventory_policies
            (dataset_id, product_key, lead_time_days, service_level, review_period_days, updated_at)
        SELECT dataset_id, product_key, 7, 0.95, 7, NOW()
        FROM inventory_items
    """))

    op.execute(sa.text("""
        INSERT INTO inventory_movements
            (dataset_id, product_key, movement_type, quantity_delta,
             quantity_before, quantity_after, reason, created_at)
        SELECT dataset_id, product_key, 'import', on_hand_quantity,
               0, on_hand_quantity, 'Initial stock imported from existing sales CSV.', NOW()
        FROM inventory_items
        WHERE on_hand_quantity IS NOT NULL
    """))


def downgrade():
    op.drop_index("ix_inventory_movement_item_date", table_name="inventory_movements")
    op.drop_table("inventory_movements")
    op.drop_index("ix_inventory_policy_dataset", table_name="inventory_policies")
    op.drop_table("inventory_policies")
    op.drop_index("ix_inventory_dataset_product", table_name="inventory_items")
    op.drop_index("ix_inventory_dataset_category", table_name="inventory_items")
    op.drop_table("inventory_items")
