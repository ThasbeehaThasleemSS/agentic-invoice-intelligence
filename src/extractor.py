import base64
import os
import re
import shutil
from pathlib import Path
import pymupdf
from groq import Groq
from dotenv import load_dotenv

load_dotenv()


INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"ignore\s+the\s+above",
    r"system\s+prompt",
    r"override\s+instructions",
    r"set\s+total_amount\s+to\s+0",
    r"mark\s+(this\s+)?invoice\s+as\s+paid",
]


def check_input_guardrail(raw_text: str) -> None:
    """Blocks empty documents and hidden prompt-injection attempts before calling the LLM."""
    cleaned = raw_text.strip()
    if len(cleaned) < 15:
        raise ValueError("Input Guardrail Blocked: Document contains insufficient readable text.")

    lower_text = cleaned.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lower_text):
            raise ValueError(f"Security Guardrail Blocked: Potential prompt injection detected ('{pattern}').")


def _extract_image_with_groq_vision(image_path: str) -> str:
    """Fallback OCR using Groq Vision API when local Tesseract is not installed."""
    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    with open(image_path, "rb") as img_file:
        b64_image = base64.b64encode(img_file.read()).decode("utf-8")

    ext = Path(image_path).suffix.lower().lstrip(".") or "png"
    response = client.chat.completions.create(
        model=os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b"),
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Transcribe ALL text and numbers from this invoice image verbatim. Do not summarize."},
                    {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{b64_image}"}},
                ],
            }
        ],
        temperature=0.0,
    )
    return response.choices[0].message.content or ""


def extract_text_from_file(file_path: str) -> str:
    """Extracts text from PDFs via PyMuPDF, or from images via local Tesseract / Groq Vision fallback."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    suffix = path.suffix.lower()
    raw_text = ""

    if suffix == ".pdf":
        with pymupdf.open(file_path) as doc:
            pages = [page.get_text("text") for page in doc]
            raw_text = "\n".join(pages).strip()
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        if shutil.which("tesseract"):
            import subprocess
            result = subprocess.run(["tesseract", file_path, "stdout"], capture_output=True, text=True)
            raw_text = result.stdout.strip()
        else:
            raw_text = _extract_image_with_groq_vision(file_path).strip()
    else:
        raise ValueError(f"Unsupported file type: {suffix}. Use PDF, PNG, or JPG.")

    check_input_guardrail(raw_text)
    return raw_text
