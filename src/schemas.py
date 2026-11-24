from typing import List, Optional
from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str = Field(..., description="Name or description of the billed item or service")
    quantity: float = Field(default=1.0, description="Quantity purchased")
    unit_price: float = Field(..., description="Price per unit")
    amount: float = Field(..., description="Total amount for this line item")


class InvoiceData(BaseModel):
    invoice_number: str = Field(..., description="Unique invoice or bill number")
    vendor_name: str = Field(..., description="Name of the company or vendor issuing the invoice")
    invoice_date: str = Field(..., description="Invoice date in YYYY-MM-DD format")
    currency: str = Field(default="USD", description="3-letter currency code e.g. USD, INR, EUR")
    line_items: List[LineItem] = Field(default_factory=list, description="List of itemized charges if present")
    subtotal: Optional[float] = Field(default=None, description="Subtotal before tax and discounts")
    tax_amount: float = Field(default=0.0, description="Total tax amount (e.g. GST, VAT, Sales Tax)")
    discount_amount: float = Field(default=0.0, description="Total discount applied if any")
    total_amount: float = Field(..., description="Final total payable amount")


class ExtractionResponse(BaseModel):
    request_id: str
    filename: str
    status: str  # "SUCCESS" or "NEEDS_HUMAN_REVIEW"
    retry_count: int
    latency_seconds: float
    validation_errors: List[str] = Field(default_factory=list)
    data: Optional[InvoiceData] = None
