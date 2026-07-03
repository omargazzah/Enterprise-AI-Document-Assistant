import os
import tempfile
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.chat import answer_question
from app.services.extractors import extract_document

load_dotenv()

app = FastAPI(title="Enterprise AI Document Assistant Python Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    # The Node API sends only documents that belong to the authenticated user.
    question: str
    documents: list[dict[str, Any]]
    history: list[dict[str, str]] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/extract")
async def extract(file: UploadFile = File(...)) -> dict[str, Any]:
    # UploadFile is streamed to a temporary file so parser libraries can read from disk.
    suffix = os.path.splitext(file.filename or "")[1]

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        while chunk := await file.read(1024 * 1024):
            tmp.write(chunk)
        temp_path = tmp.name

    try:
        extraction = extract_document(temp_path, file.content_type or "", file.filename or "")
        text = extraction.get("text", "")
        return {
            "text": text,
            "characters": len(text),
            "excelMetadata": extraction.get("excelMetadata"),
        }
    finally:
        os.remove(temp_path)


@app.post("/chat")
async def chat(request: ChatRequest) -> dict[str, Any]:
    return answer_question(
        question=request.question,
        documents=request.documents,
        history=request.history,
    )
