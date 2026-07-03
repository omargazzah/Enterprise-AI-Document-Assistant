import os
import math
from typing import Any

import pandas as pd
from docx import Document
from pypdf import PdfReader


def extract_document(path: str, mime_type: str, filename: str) -> dict[str, Any]:
    """Extract text plus optional structured metadata from a supported document."""
    extension = os.path.splitext(filename)[1].lower()

    if extension == ".xlsx":
        excel_metadata = extract_xlsx_metadata(path)
        return {
            "text": excel_metadata_to_text(excel_metadata),
            "excelMetadata": excel_metadata,
        }

    return {"text": extract_text(path, mime_type, filename), "excelMetadata": None}


def extract_text(path: str, mime_type: str, filename: str) -> str:
    """Route a file to the appropriate text extraction function."""
    extension = os.path.splitext(filename)[1].lower()

    if mime_type == "application/pdf" or extension == ".pdf":
        return extract_pdf(path)

    if extension == ".docx":
        return extract_docx(path)

    if mime_type == "text/plain" or extension == ".txt":
        return extract_txt(path)

    raise ValueError("Unsupported document type")


def extract_pdf(path: str) -> str:
    """Extract text from every readable page in a PDF."""
    reader = PdfReader(path)
    pages = []

    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"[Page {index}]\n{text}")

    return "\n\n".join(pages)


def extract_docx(path: str) -> str:
    """Extract paragraphs and table cells from a Word document."""
    document = Document(path)
    parts: list[str] = []

    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text)

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    return "\n".join(parts)


def extract_xlsx_metadata(path: str) -> dict[str, Any]:
    """Read every Excel sheet with pandas and preserve columns, types, and rows."""
    workbook = pd.read_excel(path, sheet_name=None, engine="openpyxl")
    sheets: list[dict[str, Any]] = []

    for sheet_name, frame in workbook.items():
        frame = frame.dropna(how="all")
        frame.columns = [str(column).strip() for column in frame.columns]
        clean_frame = frame.where(pd.notnull(frame), None)

        rows = [_json_safe(row) for row in clean_frame.to_dict(orient="records")]

        sheets.append(
            {
                "name": str(sheet_name),
                "columns": list(clean_frame.columns),
                "types": {column: str(dtype) for column, dtype in clean_frame.dtypes.items()},
                "rowCount": int(len(clean_frame)),
                "sampleRows": rows[:5],
                "rows": rows,
            }
        )

    return {"sheets": sheets}


def excel_metadata_to_text(metadata: dict[str, Any]) -> str:
    """Convert structured Excel metadata to a compact text preview."""
    parts: list[str] = []

    for sheet in metadata.get("sheets", []):
        parts.append(f"[Sheet: {sheet['name']}]")
        parts.append(" | ".join(sheet.get("columns", [])))

        for row in sheet.get("sampleRows", []):
            values = [str(row.get(column, "")) for column in sheet.get("columns", [])]
            parts.append(" | ".join(values))

        parts.append(f"Rows: {sheet.get('rowCount', 0)}")

    return "\n".join(parts)


def _json_safe(value: Any) -> Any:
    """Convert pandas/numpy values into plain JSON-compatible Python values."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}

    if isinstance(value, list):
        return [_json_safe(item) for item in value]

    if value is None:
        return None

    if hasattr(value, "isoformat"):
        return value.isoformat()

    if isinstance(value, float) and math.isnan(value):
        return None

    if hasattr(value, "item"):
        return value.item()

    return value


def extract_txt(path: str) -> str:
    """Read plain text with a forgiving fallback for enterprise file exports."""
    try:
        with open(path, "r", encoding="utf-8") as file:
            return file.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="latin-1") as file:
            return file.read()
