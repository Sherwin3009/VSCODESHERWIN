import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from sqlalchemy import (
    create_engine, Column, Integer, String, Float, DateTime, Text, JSON
)
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost:5432/po_automation")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class EmailTracking(Base):
    __tablename__ = "email_tracking"

    email_id = Column(String, primary_key=True, index=True)
    total_pos = Column(Integer, default=0)
    completed_count = Column(Integer, default=0)
    failed_count = Column(Integer, default=0)
    duplicate_pos = Column(JSON, default=list)
    status = Column(String, default="PROCESSING")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class POTracking(Base):
    __tablename__ = "po_tracking"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email_id = Column(String, index=True)
    po_number = Column(String, unique=True, index=True, nullable=True)
    file_sha256 = Column(String, unique=True, index=True, nullable=False)
    file_path = Column(String, nullable=False)
    tender_category = Column(String, nullable=True)
    tender_number = Column(String, nullable=True)
    buyer_json = Column(JSON, nullable=True)
    consignee_json = Column(JSON, nullable=True)
    items_json = Column(JSON, nullable=True)
    basic_price = Column(Float, default=0.0)
    gst = Column(Float, default=0.0)
    grand_total = Column(Float, default=0.0)
    confidence_score = Column(Float, default=0.0)
    status = Column(String, default="PENDING")  # PENDING, SUCCESS, NEEDS_REVIEW, DUPLICATE
    error_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ConfigRule(Base):
    __tablename__ = "config_rules"

    rule_type = Column(String, primary_key=True)  # e.g., 'tender_mapping'
    rule_payload = Column(JSON, nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class VendorMemory(Base):
    __tablename__ = "vendor_memory"

    vendor_name = Column(String, primary_key=True)
    few_shot_example = Column(JSON, nullable=False)
    notes = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# =========================================================================
# NEW: 2-Tier Auto-Learn Engine Tables (Category-First + Self-Learning)
# =========================================================================

class CategoryTaxonomy(Base):
    __tablename__ = "category_taxonomy"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category_name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=False)
    default_maincategory = Column(String(150), nullable=True)
    default_salesperson = Column(String(100), nullable=True)
    subcategory_prefix = Column(String(20), default="EL")


class TenderCategoryRule(Base):
    __tablename__ = "tender_category_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tender_prefix = Column(String(50), unique=True, index=True, nullable=False)
    category_name = Column(String(100), nullable=False)
    source = Column(String(30), default="MANUAL")  # MANUAL | AUTO_LEARNED
    confidence = Column(Float, default=1.0)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


def init_db():
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()
    print("Database tables initialized successfully.")