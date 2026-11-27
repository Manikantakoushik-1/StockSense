"""Initial StockSense dataset and sales-record schema."""

from alembic import op
import sqlalchemy as sa

revision = "0001_data_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "datasets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("rows_received", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rejected_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("quality_report", sa.JSON(), nullable=False),
        sa.Column("date_min", sa.Date(), nullable=True),
        sa.Column("date_max", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("content_sha256", name="uq_datasets_content_sha256"),
    )
    op.create_index("ix_datasets_created_at", "datasets", ["created_at"])

    op.create_table(
        "sales_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("transaction_id", sa.String(length=120), nullable=True),
        sa.Column("product_id", sa.String(length=120), nullable=True),
        sa.Column("product", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=180), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("unit_cost", sa.Float(), nullable=True),
        sa.Column("current_stock", sa.Float(), nullable=True),
        sa.Column("revenue", sa.Float(), nullable=False),
    )
    op.create_index(
        "ix_sales_records_dataset_date",
        "sales_records",
        ["dataset_id", "transaction_date"],
    )
    op.create_index(
        "ix_sales_records_dataset_product",
        "sales_records",
        ["dataset_id", "product"],
    )
    op.create_index(
        "ix_sales_records_dataset_transaction",
        "sales_records",
        ["dataset_id", "transaction_id"],
    )


def downgrade():
    op.drop_index("ix_sales_records_dataset_transaction", table_name="sales_records")
    op.drop_index("ix_sales_records_dataset_product", table_name="sales_records")
    op.drop_index("ix_sales_records_dataset_date", table_name="sales_records")
    op.drop_table("sales_records")
    op.drop_index("ix_datasets_created_at", table_name="datasets")
    op.drop_table("datasets")
