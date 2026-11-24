import json
import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from src.schemas import ExtractionResponse

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./invoices.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class InvoiceRecord(Base):
    __tablename__ = "processed_invoices"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String(32), unique=True, index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    status = Column(String(50), nullable=False)  # SUCCESS or NEEDS_HUMAN_REVIEW
    invoice_number = Column(String(100), nullable=True)
    vendor_name = Column(String(255), nullable=True)
    total_amount = Column(Float, nullable=True)
    currency = Column(String(10), nullable=True)
    retry_count = Column(Integer, default=0)
    latency_seconds = Column(Float, nullable=False)
    validation_errors = Column(Text, default="[]")
    extracted_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def save_extraction_result(result: ExtractionResponse) -> None:
    db = SessionLocal()
    try:
        record = InvoiceRecord(
            request_id=result.request_id,
            filename=result.filename,
            status=result.status,
            invoice_number=result.data.invoice_number if result.data else None,
            vendor_name=result.data.vendor_name if result.data else None,
            total_amount=result.data.total_amount if result.data else None,
            currency=result.data.currency if result.data else None,
            retry_count=result.retry_count,
            latency_seconds=result.latency_seconds,
            validation_errors=json.dumps(result.validation_errors),
            extracted_json=result.data.model_dump_json() if result.data else None,
        )
        db.add(record)
        db.commit()
    finally:
        db.close()
