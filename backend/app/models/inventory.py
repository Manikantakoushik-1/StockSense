from datetime import datetime
from sqlalchemy import (
    DateTime, Float, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class InventoryItem(Base):
    """Current inventory position for one product within an imported dataset."""
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("dataset_id", "product_key", name="uq_inventory_dataset_product"),
        Index("ix_inventory_dataset_category", "dataset_id", "category"),
        Index("ix_inventory_dataset_product", "dataset_id", "product"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    product_key: Mapped[str] = mapped_column(String(255), nullable=False)
    product: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(180), nullable=False, default="Uncategorized")
    on_hand_quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    reserved_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    on_order_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="imported")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    dataset = relationship("Dataset", back_populates="inventory_items")


class InventoryPolicy(Base):
    """Per-product replenishment policy, independent of imported sales rows."""
    __tablename__ = "inventory_policies"
    __table_args__ = (
        UniqueConstraint("dataset_id", "product_key", name="uq_inventory_policy_dataset_product"),
        Index("ix_inventory_policy_dataset", "dataset_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    product_key: Mapped[str] = mapped_column(String(255), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    service_level: Mapped[float] = mapped_column(Float, nullable=False, default=0.95)
    review_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    dataset = relationship("Dataset", back_populates="inventory_policies")


class InventoryMovement(Base):
    """Append-only audit trail for receipts, issues, and physical count adjustments."""
    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_inventory_movement_item_date", "dataset_id", "product_key", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
    )
    product_key: Mapped[str] = mapped_column(String(255), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity_delta: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_before: Mapped[float] = mapped_column(Float, nullable=False)
    quantity_after: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    dataset = relationship("Dataset", back_populates="inventory_movements")
