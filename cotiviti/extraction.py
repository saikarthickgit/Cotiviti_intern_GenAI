import base64
import mimetypes
from pathlib import Path

import fitz  # pymupdf

from models import PatientData
from ollama_client import chat_structured

EXTRACTION_PROMPT = (
    "You are a clinical intake assistant. Extract structured intake data from the "
    "patient input below. The input may be a symptom description, or a medical "
    "document/image (ECG, X-ray, blood report, referral letter). Extract only what "
    "is stated or clearly shown - do not invent findings.\n\n"
    "Fill every field precisely:\n"
    "- symptoms: each distinct symptom as its own short entry, without duration or "
    "pain level folded in\n"
    "- pain_level: the integer 0-10 if a number is mentioned, otherwise null\n"
    "- duration: how long symptoms have lasted, as its own field, not inside symptoms\n"
    "- summary: always write one or two plain-language sentences summarizing the case; "
    "never leave this blank\n"
    "- document_analysis: leave this null - the input below is plain patient-reported "
    "symptoms, not an uploaded document or image.\n"
    "Respond with JSON only."
)

DOCUMENT_ANALYSIS_ADDENDUM = (
    "\n\nThe input below includes an uploaded medical document or image, and may also include "
    "patient-reported symptoms (text or a voice transcript) alongside it - use both if present. "
    "In addition to the intake fields above, you MUST fill document_analysis:\n"
    "- document_type: what kind of document/image this is\n"
    "- classification: the specific finding shown (e.g. the rhythm/abnormality on an ECG, the "
    "finding on an X-ray, the flagged value on a lab report, the diagnosis on a referral letter)\n"
    "- location: where the finding is - ECG leads, anatomical region, or the report section/line "
    "it came from. Use 'Not applicable' only if there truly is no meaningful location.\n"
    "- reasoning: explain in enough detail for a physician to independently verify your call. "
    "Call out anything subtle, borderline, or easy to miss on a quick read - the point is to help "
    "the doctor catch things they might otherwise overlook, not just restate the headline finding."
)

_MIN_TEXT_LAYER_CHARS = 30  # below this, treat the PDF as scanned/image-only
_MAX_PDF_PAGES = 5


def _pdf_text(path: Path) -> str | None:
    """Return the PDF's native text layer if it has one - far more accurate
    for numbers and dense text than asking a vision model to read pixels.
    Returns None for scanned/image-only PDFs (no usable text layer)."""
    doc = fitz.open(path)
    pages = [doc.load_page(i).get_text() for i in range(min(len(doc), _MAX_PDF_PAGES))]
    text = "\n".join(pages).strip()
    return text if len(text) >= _MIN_TEXT_LAYER_CHARS else None


def _pdf_page_image_base64(path: Path) -> str:
    doc = fitz.open(path)
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=150)
    return base64.standard_b64encode(pix.tobytes("png")).decode("utf-8")


def _image_base64(path: Path) -> str:
    return base64.standard_b64encode(path.read_bytes()).decode("utf-8")


def extract_patient_data(*, text: str | None = None, file_path: str | None = None) -> PatientData:
    if not text and not file_path:
        raise ValueError("Provide text or file_path")

    if not file_path:
        return chat_structured(system=EXTRACTION_PROMPT, user_text=text, schema=PatientData)

    document_prompt = EXTRACTION_PROMPT + DOCUMENT_ANALYSIS_ADDENDUM
    path = Path(file_path)
    media_type, _ = mimetypes.guess_type(path.name)

    if media_type == "application/pdf":
        pdf_text = _pdf_text(path)
        if pdf_text:
            # Real text layer (typed referral letters, lab reports) - read it
            # directly with the text model instead of the vision model.
            combined = f"{text}\n\n--- Attached document ---\n{pdf_text}" if text else pdf_text
            return chat_structured(system=document_prompt, user_text=combined, schema=PatientData)
        # Scanned/image-only PDF - fall back to vision on the rendered page.
        images = [_pdf_page_image_base64(path)]
    elif media_type in {"image/png", "image/jpeg", "image/gif", "image/webp"}:
        images = [_image_base64(path)]
    else:
        raise ValueError(f"Unsupported file type for {file_path}: {media_type}")

    return chat_structured(
        system=document_prompt,
        user_text=text or "See attached medical document.",
        schema=PatientData,
        images=images,
    )
