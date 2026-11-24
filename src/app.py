import logging
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
# from fastapi.responses import JSONResponse

from src.agent_graph import run_invoice_pipeline
from src.database import SessionLocal, InvoiceRecord, init_db, save_extraction_result
from src.schemas import ExtractionResponse

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}',
)
logger = logging.getLogger("invoice-agent-api")

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("Database initialized and Invoice Intelligence API ready.")
    yield


app = FastAPI(
    title="Autonomous Enterprise Invoice & Document Intelligence Agent",
    description="Stateful LangGraph multi-agent extraction pipeline with deterministic validation and self-healing retries.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "agentic-invoice-intelligence"}


@app.post("/api/v1/process-invoice", response_model=ExtractionResponse)
async def process_invoice(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{suffix}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            shutil.copyfileobj(file.file, tmp)
            tmp_path = tmp.name

        logger.info(f"Processing uploaded invoice: {file.filename}")
        result = run_invoice_pipeline(tmp_path, file.filename or "uploaded_invoice")
        save_extraction_result(result)
        logger.info(
            f"Completed request_id={result.request_id} status={result.status} "
            f"retries={result.retry_count} latency={result.latency_seconds}s"
        )
        return result

    except ValueError as guard_err:
        logger.warning(f"Guardrail blocked {file.filename}: {guard_err}")
        raise HTTPException(status_code=422, detail=str(guard_err))
    except Exception as exc:
        logger.error(f"Pipeline failure for {file.filename}: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal extraction error: {str(exc)}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.get("/api/v1/invoices")
async def list_processed_invoices(limit: int = 20):
    db = SessionLocal()
    try:
        records = db.query(InvoiceRecord).order_by(InvoiceRecord.id.desc()).limit(limit).all()
        return [
            {
                "request_id": r.request_id,
                "filename": r.filename,
                "status": r.status,
                "invoice_number": r.invoice_number,
                "vendor_name": r.vendor_name,
                "total_amount": r.total_amount,
                "currency": r.currency,
                "retry_count": r.retry_count,
                "latency_seconds": r.latency_seconds,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ]
    finally:
        db.close()
