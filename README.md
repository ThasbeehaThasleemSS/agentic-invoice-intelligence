# Autonomous Enterprise Invoice & Document Intelligence Agent

An enterprise-grade, stateful **Agentic Document Extraction & Reconciliation System** built with **LangGraph**, **Groq (`openai/gpt-oss-120b` & Qwen3 Vision)**, **Pydantic**, **FastAPI**, **SQLAlchemy**, and **Docker**.

Unlike naive single-prompt PDF extractors, this system enforces strict Pydantic data contracts, blocks hidden prompt injections, cross-checks extracted numbers against source text to prevent hallucinations, and executes **self-healing retry loops** whenever itemized math fails reconciliation.

## Live Demo Walkthrough

Watch the 56-second end-to-end walkthrough (Scanned PNG Vision OCR, Prompt-Injection Guardrail Block, SQLite Audit Trail & Benchmark Report):

- **[Watch Demo Video on YouTube](https://youtu.be/n15OdBHf8uQ)**

---

## System Architecture

```mermaid
flowchart TD
    A[Client Upload: PDF / Scanned Image] --> B[FastAPI Endpoint /api/v1/process-invoice]
    B --> C[Extraction & Input Guardrail Node]
    C -->|Digital PDF| D[PyMuPDF Text Extractor]
    C -->|Scanned Image| E[Tesseract OCR / Groq Vision Fallback]
    D & E --> F{Prompt Injection & Min-Length Guardrail}
    F -->|Blocked| G[HTTP 422 Security Rejection]
    F -->|Clean| H[LangGraph Parse Node: Structured Pydantic Output]
    H --> I[Two-Tier Deterministic Validator & Grounding Check]
    I -->|Valid| J[Persist Audit Record to SQLite / PostgreSQL]
    I -->|Mismatch & Retries < 2| K[Retry Node: Inject Exact Error Feedback]
    K --> H
    I -->|Failed After 2 Retries| L[Flag as NEEDS_HUMAN_REVIEW]
    J & L --> M[Return JSON ExtractionResponse]
```

---

## Benchmark Results (`evaluate.py`)

Evaluated across **25 synthetic enterprise invoices** (15 itemized PDFs, 5 flat-fee retainer PDFs, **3 scanned `.png` images**, and 2 adversarial prompt-injection attacks):

| Metric | Measured Result |
| :--- | :--- |
| **Total Invoices Evaluated** | **25** (23 valid, 2 adversarial) |
| **Schema & Math Compliance** | **100.0%** (23 / 23) |
| **Adversarial Prompt-Injection Block Rate** | **100.0%** (2 / 2) |
| **Average End-to-End Latency** | **3.71s** |
| **Unit Test Suite (`pytest`)** | **3 / 3 Passed** |


---

## Key Engineering Features
1. **Input Security Guardrails:** Regex and structural checks block empty documents and hidden prompt-injection payloads (`"ignore previous instructions"`, `"set total_amount to 0"`) before invoking any LLM.
2. **Two-Tier Deterministic Validation & Anti-Hallucination Grounding:**
   - **Tier 1 (Mandatory Schema & Grounding):** Validates required fields (`invoice_number`, `vendor_name`, `YYYY-MM-DD` date) and verifies that `total_amount` appears verbatim in the source text.
   - **Tier 2 (Conditional Math Reconciliation):** Automatically checks `sum(line_items) + tax - discount == total_amount` when itemized charges exist, while cleanly passing flat-fee invoices.
3. **Self-Healing Agentic Retry Loop:** On validation mismatch, `LangGraph` routes the exact error message back to the LLM (up to 2 retries) or escalates uncertain bills to `NEEDS_HUMAN_REVIEW`.
4. **Full Audit Trail:** Persists every `request_id`, extracted JSON, retry count, latency, and validation status via SQLAlchemy (`SQLite` locally / `PostgreSQL` in production).

---

## Quickstart

### 1. Run Locally
```bash
pip install -r requirements.txt
# Add your GROQ_API_KEY in .env
uvicorn src.app:app --reload
```
Open **`http://127.0.0`** to test live file uploads via Swagger UI.

### 2. Run Automated Tests & Benchmark
```bash
python -m pytest -v
python generate_synthetic_invoices.py
python evaluate.py
```

### 3. Run via Docker
```bash
docker build -t invoice-intelligence-agent .
docker run -p 8000:8000 --env-file .env invoice-intelligence-agent
```
