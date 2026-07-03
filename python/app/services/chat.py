import os
from typing import Any

from langchain_core.prompts import ChatPromptTemplate

from app.services.excel_analyzer import analyze_excel_question


def answer_question(question: str, documents: list[dict[str, Any]], history: list[dict[str, str]]) -> dict[str, Any]:
    """Answer a user question from uploaded documents."""
    excel_documents = [document for document in documents if _is_excel_document(document)]

    if excel_documents:
        for document in _rank_documents(excel_documents, question):
            result = analyze_excel_question(document, question)

            if result.get("handled"):
                return {
                    "answer": result["answer"],
                    "sources": [{"id": str(document.get("id", "")), "name": document.get("original_name", "Excel file")}],
                }

    context, sources = _build_text_context(documents, question)

    if not context:
        return {
            "answer": "Upload at least one processed document before asking document-specific questions.",
            "sources": [],
        }

    if not os.getenv("OPENAI_API_KEY"):
        return {
            "answer": (
                "No OPENAI_API_KEY is configured. I can answer structured Excel questions locally, "
                "but free-form questions over PDF, Word, or TXT documents require an AI model. "
                "Select an Excel document or configure OPENAI_API_KEY."
            ),
            "sources": sources,
        }

    return _answer_with_model(question, context, history, sources)


def _is_excel_document(document: dict[str, Any]) -> bool:
    """Detect Excel documents from MIME type, filename, or stored metadata."""
    name = str(document.get("original_name", "")).lower()
    mime_type = str(document.get("mime_type", "")).lower()
    return name.endswith(".xlsx") or "spreadsheet" in mime_type or bool(document.get("excel_metadata"))


def _rank_documents(documents: list[dict[str, Any]], question: str) -> list[dict[str, Any]]:
    """Prioritize documents whose filename, columns, or extracted text match the question."""
    normalized_question = question.lower()

    def score(document: dict[str, Any]) -> int:
        name = str(document.get("original_name", "")).lower()
        text = str(document.get("extracted_text", "")).lower()
        metadata_text = str(document.get("excel_metadata") or "").lower()
        terms = [term for term in normalized_question.replace("?", " ").split() if len(term) > 2]
        return sum(name.count(term) * 10 + text.count(term) + metadata_text.count(term) for term in terms)

    return sorted(documents, key=score, reverse=True)


def _build_text_context(
    documents: list[dict[str, Any]], question: str, max_chars: int = 18000
) -> tuple[str, list[dict[str, str]]]:
    """Build a compact text context for non-Excel documents."""
    parts: list[str] = []
    sources: list[dict[str, str]] = []
    remaining = max_chars

    for document in _rank_documents(documents, question):
        name = document.get("original_name", "Untitled document")
        text = (document.get("extracted_text") or "").strip()

        if not text or remaining <= 0:
            continue

        snippet = text[:remaining]
        parts.append(f"Document: {name}\n{snippet}")
        sources.append({"id": str(document.get("id", "")), "name": name})
        remaining -= len(snippet)

    return "\n\n---\n\n".join(parts), sources


def _answer_with_model(
    question: str,
    context: str,
    history: list[dict[str, str]],
    sources: list[dict[str, str]],
) -> dict[str, Any]:
    """Use LangChain and the configured model for complex document questions."""
    from langchain_openai import ChatOpenAI

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are an enterprise document assistant. Answer only from the supplied document context. "
                "If the answer is not present, say that the uploaded documents do not contain enough information.",
            ),
            (
                "human",
                "Conversation history:\n{history}\n\nDocument context:\n{context}\n\nQuestion:\n{question}",
            ),
        ]
    )

    model = ChatOpenAI(model="gpt-4o-mini", temperature=0.2)
    response = (prompt | model).invoke(
        {
            "history": _format_history(history),
            "context": context,
            "question": question,
        }
    )

    return {"answer": response.content, "sources": sources}


def _format_history(history: list[dict[str, str]], max_messages: int = 8) -> str:
    """Format recent conversation turns for the model."""
    recent = history[-max_messages:]
    return "\n".join(f"{item.get('role', 'user')}: {item.get('content', '')}" for item in recent)

