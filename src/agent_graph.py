import os
import re
import time
import uuid
from typing import List, Optional, TypedDict
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph
from tenacity import retry, stop_after_attempt, wait_exponential

from src.extractor import extract_text_from_file
from src.schemas import ExtractionResponse, InvoiceData

load_dotenv()


class AgentState(TypedDict):
    file_path: str
    raw_text: str
    extracted_data: Optional[InvoiceData]
    validation_errors: List[str]
    retry_count: int
    status: str


def _get_structured_llm():
    llm = ChatGroq(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0.0,
    )
    return llm.with_structured_output(InvoiceData)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=6))
def _invoke_llm_with_retry(prompt: str) -> InvoiceData:
    structured_llm = _get_structured_llm()
    return structured_llm.invoke(prompt)


def extract_node(state: AgentState) -> dict:
    raw_text = extract_text_from_file(state["file_path"])
    return {"raw_text": raw_text, "retry_count": 0, "validation_errors": []}


def parse_node(state: AgentState) -> dict:
    errors = state.get("validation_errors", [])
    retry_num = state.get("retry_count", 0)

    feedback_block = ""
    if errors and retry_num > 0:
        feedback_block = (
            "\n\nPREVIOUS EXTRACTION FAILED VALIDATION WITH THESE ERRORS:\n"
            + "\n".join(f"- {err}" for err in errors)
            + "\nCarefully re-read the raw invoice text above and fix these exact discrepancies."
        )

    prompt = (
        "You are a precision enterprise financial data extraction agent. "
        "Extract structured invoice fields strictly from the provided text. "
        "Do NOT invent or guess values not present in the text. "
        "Convert dates to YYYY-MM-DD.\n\n"
        f"RAW INVOICE TEXT:\n{state['raw_text']}"
        f"{feedback_block}"
    )

    invoice_obj = _invoke_llm_with_retry(prompt)
    return {"extracted_data": invoice_obj}


def validate_node(state: AgentState) -> dict:
    """Two-tier deterministic validator + anti-hallucination numeric grounding check."""
    data = state.get("extracted_data")
    raw_text = state.get("raw_text", "")
    errors: List[str] = []

    if data is None:
        return {"validation_errors": ["LLM failed to return structured InvoiceData."], "status": "INVALID"}

    # Tier 1: Mandatory fields check
    if not data.invoice_number or not data.invoice_number.strip():
        errors.append("Missing invoice_number.")
    if not data.vendor_name or not data.vendor_name.strip():
        errors.append("Missing vendor_name.")
    if data.total_amount <= 0:
        errors.append(f"Invalid total_amount ({data.total_amount}); must be greater than 0.")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", data.invoice_date.strip()):
        errors.append(f"Invalid invoice_date format ('{data.invoice_date}'); expected YYYY-MM-DD.")

    # Anti-hallucination grounding: verify total_amount digits appear in raw text
    clean_raw_numbers = re.sub(r"[,\s]", "", raw_text)
    total_str_int = str(int(data.total_amount)) if data.total_amount.is_integer() else f"{data.total_amount:.2f}"
    if total_str_int not in clean_raw_numbers and str(round(data.total_amount, 2)) not in clean_raw_numbers:
        errors.append(f"Hallucination Guardrail: total_amount {data.total_amount} not found verbatim in source text.")

    # Tier 2: Conditional math reconciliation (only runs if line items are present)
    if data.line_items:
        items_sum = round(sum(item.amount for item in data.line_items), 2)
        if data.subtotal is None:
            data.subtotal = items_sum
        expected_total = round(items_sum + data.tax_amount - data.discount_amount, 2)
        if abs(expected_total - round(data.total_amount, 2)) > 0.05:
            errors.append(
                f"Math Mismatch: sum(line_items) [{items_sum}] + tax [{data.tax_amount}] "
                f"- discount [{data.discount_amount}] = {expected_total}, but total_amount is {data.total_amount}."
            )

    status = "SUCCESS" if not errors else "INVALID"
    return {"validation_errors": errors, "status": status}


def retry_increment_node(state: AgentState) -> dict:
    return {"retry_count": state.get("retry_count", 0) + 1}


def route_after_validation(state: AgentState) -> str:
    if state["status"] == "SUCCESS":
        return "end_success"
    if state.get("retry_count", 0) < 2:
        return "retry"
    return "end_review"


def build_invoice_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("extract", extract_node)
    workflow.add_node("parse", parse_node)
    workflow.add_node("validate", validate_node)
    workflow.add_node("retry_increment", retry_increment_node)

    workflow.set_entry_point("extract")
    workflow.add_edge("extract", "parse")
    workflow.add_edge("parse", "validate")
    workflow.add_conditional_edges(
        "validate",
        route_after_validation,
        {
            "end_success": END,
            "retry": "retry_increment",
            "end_review": END,
        },
    )
    workflow.add_edge("retry_increment", "parse")
    return workflow.compile()


invoice_agent = build_invoice_graph()


def run_invoice_pipeline(file_path: str, filename: str) -> ExtractionResponse:
    start_time = time.perf_counter()
    request_id = str(uuid.uuid4())[:8]

    final_state = invoice_agent.invoke({"file_path": file_path})
    latency = round(time.perf_counter() - start_time, 3)

    final_status = "SUCCESS" if final_state["status"] == "SUCCESS" else "NEEDS_HUMAN_REVIEW"
    return ExtractionResponse(
        request_id=request_id,
        filename=filename,
        status=final_status,
        retry_count=final_state.get("retry_count", 0),
        latency_seconds=latency,
        validation_errors=final_state.get("validation_errors", []),
        data=final_state.get("extracted_data"),
    )
