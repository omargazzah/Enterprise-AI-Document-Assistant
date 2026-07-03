import os
import re
import unicodedata
from datetime import datetime
from typing import Any

import pandas as pd
from langchain_core.prompts import ChatPromptTemplate


AGGREGATIONS = {
    "average": ["moyen", "moyenne", "average", "avg"],
    "sum": ["total", "somme", "sum"],
    "max": ["maximum", "max", "plus eleve", "highest"],
    "min": ["minimum", "min", "plus bas", "lowest"],
    "count": ["combien", "nombre", "count", "how many"],
    "list": ["liste", "lister", "quels", "quelles", "qui", "list", "show"],
}

COLUMN_ALIASES = {
    "employee": ["employe", "employes", "employee", "employees", "personne", "personnes", "salarie", "salaries"],
    "name": ["nom", "name", "personne", "personnes", "employe", "employee"],
    "department": ["departement", "department", "service", "equipe", "team"],
    "manager": ["manager", "responsable", "superieur", "chef"],
    "status": ["statut", "status", "etat"],
    "salary": ["salaire", "salary", "remuneration", "pay"],
    "date": ["date", "recrute", "recrutes", "hire", "embauche", "embauches"],
}


def analyze_excel_question(document: dict[str, Any], question: str) -> dict[str, Any]:
    """Answer a question about any uploaded Excel workbook using generic pandas logic."""
    metadata = document.get("excel_metadata") or document.get("excelMetadata")

    if not metadata or not metadata.get("sheets"):
        return {
            "answer": "Ce document ne contient pas de donnees Excel structurees exploitables.",
            "handled": False,
        }

    workbook = _workbook_from_metadata(metadata)
    normalized_question = _expand_question(_normalize(question))
    selected_sheet = _select_sheet(workbook, normalized_question)

    if selected_sheet is None:
        return {
            "answer": "Je n'ai trouve aucune feuille Excel exploitable dans ce document.",
            "handled": False,
        }

    sheet_name, frame = selected_sheet

    if frame.empty:
        return {
            "answer": f"La feuille {sheet_name} ne contient aucune ligne exploitable.",
            "handled": True,
        }

    target_columns = _find_referenced_columns(frame, normalized_question)
    filter_result = _build_filters(frame, normalized_question)
    missing_reference = _missing_reference(frame, normalized_question, target_columns, filter_result["filters"])
    filtered = _apply_filters(frame, filter_result["filters"])
    aggregation = _detect_aggregation(normalized_question)
    date_result = _apply_date_filter(frame, filtered, normalized_question)

    if date_result["applied"]:
        filtered = date_result["frame"]

    if filter_result["missing_column"] or missing_reference:
        missing = filter_result["missing_column"] or missing_reference
        return {
            "answer": (
                f"Je n'ai trouve aucune colonne ou valeur correspondant a: {missing}. "
                f"Colonnes disponibles dans {sheet_name}: {', '.join(map(str, frame.columns))}."
            ),
            "handled": True,
        }

    if aggregation in {"average", "sum", "max", "min"}:
        return _numeric_aggregation_answer(sheet_name, filtered, target_columns, aggregation)

    if aggregation == "count":
        return {
            "answer": _count_answer(sheet_name, filtered, filter_result, date_result),
            "handled": True,
        }

    if target_columns and filter_result["filters"] and aggregation != "list":
        return _target_value_answer(sheet_name, filtered, target_columns, filter_result)

    if aggregation == "list" or filter_result["filters"] or date_result["applied"]:
        return _list_answer(sheet_name, filtered, target_columns or _default_display_columns(frame), filter_result, date_result)

    ai_answer = _ask_model_for_complex_excel_question(metadata, question)
    if ai_answer:
        return {"answer": ai_answer, "handled": True}

    return {
        "answer": (
            f"Je n'ai pas pu relier la question a une colonne ou une valeur du fichier. "
            f"Feuille analysee: {sheet_name}. Colonnes disponibles: {', '.join(map(str, frame.columns))}."
        ),
        "handled": True,
    }


def _workbook_from_metadata(metadata: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Recreate pandas DataFrames from the JSON metadata stored for an Excel workbook."""
    workbook: dict[str, pd.DataFrame] = {}

    for sheet in metadata.get("sheets", []):
        rows = sheet.get("rows", [])
        columns = sheet.get("columns", [])
        frame = pd.DataFrame(rows, columns=columns)
        workbook[str(sheet.get("name", "Sheet"))] = frame

    return workbook


def _select_sheet(workbook: dict[str, pd.DataFrame], normalized_question: str) -> tuple[str, pd.DataFrame] | None:
    """Select the sheet whose name, columns, and values best match the question."""
    if not workbook:
        return None

    def score(item: tuple[str, pd.DataFrame]) -> int:
        sheet_name, frame = item
        text = " ".join([sheet_name, *map(str, frame.columns)])
        sample = " ".join(frame.head(20).astype(str).to_numpy().flatten().tolist())
        searchable = _normalize(f"{text} {sample}")
        return sum(1 for token in _tokens(normalized_question) if token in searchable)

    return max(workbook.items(), key=score)


def _find_referenced_columns(frame: pd.DataFrame, normalized_question: str) -> list[str]:
    """Find columns mentioned directly or through generic aliases."""
    matches: list[str] = []

    for column in frame.columns:
        normalized_column = _normalize(str(column))
        column_tokens = set(_tokens(normalized_column))

        if normalized_column in normalized_question or column_tokens.intersection(_tokens(normalized_question)):
            matches.append(column)
            continue

        for canonical, aliases in COLUMN_ALIASES.items():
            if canonical in normalized_column and any(alias in normalized_question for alias in aliases):
                matches.append(column)
                break

    return _dedupe(matches)


def _build_filters(frame: pd.DataFrame, normalized_question: str) -> dict[str, Any]:
    """Build equality filters by matching question terms against actual cell values."""
    filters: list[dict[str, Any]] = []
    question_tokens = set(_tokens(normalized_question))

    for column in frame.columns:
        series = frame[column].dropna()

        for value in series.unique().tolist():
            normalized_value = _normalize(str(value))
            value_tokens = set(_tokens(normalized_value))

            if not value_tokens:
                continue

            if normalized_value in normalized_question or value_tokens.issubset(question_tokens):
                filters.append({"column": column, "value": value})

    return {"filters": _dedupe_filters(filters), "missing_column": None}


def _missing_reference(
    frame: pd.DataFrame,
    normalized_question: str,
    target_columns: list[str],
    filters: list[dict[str, Any]],
) -> str | None:
    """Detect likely business terms that do not match any column or cell value."""
    ignored = {
        "qui",
        "que",
        "quoi",
        "quel",
        "quelle",
        "quels",
        "quelles",
        "est",
        "sont",
        "dans",
        "pour",
        "avec",
        "apres",
        "avant",
        "combien",
        "nombre",
        "liste",
        "lister",
        "donne",
        "moyen",
        "moyenne",
        "total",
        "maximum",
        "minimum",
        "plus",
        "les",
        "des",
        "une",
        "un",
        "de",
        "du",
        "la",
        "le",
    }
    tokens = [token for token in _tokens(normalized_question) if len(token) > 2 and token not in ignored]

    if not tokens or target_columns or filters:
        return None

    searchable = _normalize(
        " ".join(map(str, frame.columns))
        + " "
        + " ".join(frame.head(50).astype(str).to_numpy().flatten().tolist())
    )
    unknown = [token for token in tokens if token not in searchable]

    return ", ".join(unknown[:3]) if unknown else None


def _apply_filters(frame: pd.DataFrame, filters: list[dict[str, Any]]) -> pd.DataFrame:
    """Apply exact value filters to a DataFrame."""
    filtered = frame

    for item in filters:
        column = item["column"]
        value = item["value"]
        filtered = filtered[filtered[column].astype(str).map(_normalize) == _normalize(str(value))]

    return filtered


def _apply_date_filter(frame: pd.DataFrame, filtered: pd.DataFrame, normalized_question: str) -> dict[str, Any]:
    """Apply generic before/after year or date filters when the question asks for them."""
    operator = None

    if any(term in normalized_question for term in ["apres", "after", "depuis", "superieur a"]):
        operator = "after"
    elif any(term in normalized_question for term in ["avant", "before", "inferieur a"]):
        operator = "before"

    if not operator:
        return {"applied": False, "frame": filtered, "description": ""}

    match = re.search(r"\b(19\d{2}|20\d{2})(?:-\d{2}-\d{2})?\b", normalized_question)
    if not match:
        return {"applied": False, "frame": filtered, "description": ""}

    raw_date = match.group(0)
    threshold = pd.to_datetime(raw_date, errors="coerce")

    if pd.isna(threshold):
        return {"applied": False, "frame": filtered, "description": ""}

    date_columns = [column for column in frame.columns if _looks_like_date_column(column, frame[column])]

    if not date_columns:
        return {"applied": False, "frame": filtered, "description": ""}

    date_column = date_columns[0]
    dates = pd.to_datetime(filtered[date_column], errors="coerce")

    if operator == "after" and re.fullmatch(r"\d{4}", raw_date):
        mask = dates.dt.year > int(raw_date)
    elif operator == "before" and re.fullmatch(r"\d{4}", raw_date):
        mask = dates.dt.year < int(raw_date)
    elif operator == "after":
        mask = dates > threshold
    else:
        mask = dates < threshold

    return {
        "applied": True,
        "frame": filtered[mask.fillna(False)],
        "description": f"{date_column} {operator} {raw_date}",
    }


def _numeric_aggregation_answer(
    sheet_name: str, frame: pd.DataFrame, target_columns: list[str], aggregation: str
) -> dict[str, Any]:
    """Calculate count/sum/average/min/max for the best numeric column."""
    numeric_columns = [
        column
        for column in (target_columns or list(frame.columns))
        if pd.to_numeric(frame[column], errors="coerce").notna().any()
    ]

    if not numeric_columns:
        return {
            "answer": (
                f"Je n'ai trouve aucune colonne numerique pour calculer {aggregation}. "
                f"Colonnes disponibles dans {sheet_name}: {', '.join(map(str, frame.columns))}."
            ),
            "handled": True,
        }

    column = numeric_columns[0]
    values = pd.to_numeric(frame[column], errors="coerce").dropna()

    operations = {
        "average": values.mean,
        "sum": values.sum,
        "max": values.max,
        "min": values.min,
    }
    result = operations[aggregation]()
    labels = {"average": "moyenne", "sum": "somme", "max": "maximum", "min": "minimum"}

    return {
        "answer": f"Dans la feuille {sheet_name}, la {labels[aggregation]} de {column} est {result:.2f}.",
        "handled": True,
    }


def _count_answer(sheet_name: str, frame: pd.DataFrame, filter_result: dict[str, Any], date_result: dict[str, Any]) -> str:
    """Format a count answer with the filters that were applied."""
    details = _filter_description(filter_result, date_result)
    suffix = f" pour {details}" if details else ""
    return f"Dans la feuille {sheet_name}, j'ai trouve {len(frame)} ligne(s){suffix}."


def _target_value_answer(
    sheet_name: str, frame: pd.DataFrame, target_columns: list[str], filter_result: dict[str, Any]
) -> dict[str, Any]:
    """Return requested column values after filters, such as a manager for a named employee."""
    if frame.empty:
        return {"answer": f"Aucune ligne ne correspond a {_filter_description(filter_result, {'applied': False})}.", "handled": True}

    column = target_columns[0]
    values = _dedupe([str(value) for value in frame[column].dropna().tolist()])

    if not values:
        return {"answer": f"La colonne {column} ne contient pas de valeur pour cette question.", "handled": True}

    return {
        "answer": f"Dans la feuille {sheet_name}, {column} = {', '.join(values[:10])}.",
        "handled": True,
    }


def _list_answer(
    sheet_name: str,
    frame: pd.DataFrame,
    columns: list[str],
    filter_result: dict[str, Any],
    date_result: dict[str, Any],
) -> dict[str, Any]:
    """Format filtered rows in a compact readable list."""
    if frame.empty:
        return {"answer": f"Aucune ligne ne correspond a {_filter_description(filter_result, date_result)}.", "handled": True}

    selected_columns = [column for column in columns if column in frame.columns] or _default_display_columns(frame)
    lines = [f"Dans la feuille {sheet_name}, voici les resultats:"]

    for row in frame[selected_columns].head(10).to_dict(orient="records"):
        lines.append("- " + " | ".join(f"{key}: {value}" for key, value in row.items()))

    if len(frame) > 10:
        lines.append(f"... {len(frame) - 10} ligne(s) supplementaire(s).")

    return {"answer": "\n".join(lines), "handled": True}


def _ask_model_for_complex_excel_question(metadata: dict[str, Any], question: str) -> str | None:
    """Ask the LLM for complex Excel questions using schema, summary, and examples."""
    if not os.getenv("OPENAI_API_KEY"):
        return None

    from langchain_openai import ChatOpenAI

    summary = _metadata_summary(metadata)
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You answer questions about an uploaded Excel workbook. Use only the provided workbook schema, "
                "summary, and example rows. If the answer cannot be inferred, say which columns are missing.",
            ),
            ("human", "Workbook summary:\n{summary}\n\nQuestion:\n{question}"),
        ]
    )
    model = ChatOpenAI(model="gpt-4o-mini", temperature=0.1)
    response = (prompt | model).invoke({"summary": summary, "question": question})
    return response.content


def _metadata_summary(metadata: dict[str, Any]) -> str:
    """Build a compact workbook summary for complex LLM reasoning."""
    parts: list[str] = []

    for sheet in metadata.get("sheets", []):
        parts.append(f"Sheet: {sheet.get('name')}")
        parts.append(f"Columns: {', '.join(sheet.get('columns', []))}")
        parts.append(f"Types: {sheet.get('types', {})}")
        parts.append(f"Rows: {sheet.get('rowCount', 0)}")
        parts.append(f"Examples: {sheet.get('sampleRows', [])}")

    return "\n".join(parts)


def _detect_aggregation(normalized_question: str) -> str | None:
    """Detect generic aggregate or list intent from the question."""
    for operation, terms in AGGREGATIONS.items():
        if any(term in normalized_question for term in terms):
            return operation

    return None


def _default_display_columns(frame: pd.DataFrame) -> list[str]:
    """Choose useful columns for row display without assuming a fixed workbook schema."""
    preferred = []

    for column in frame.columns:
        normalized_column = _normalize(str(column))
        if any(alias in normalized_column for alias in ["name", "nom", "employee", "employe", "department", "status", "manager"]):
            preferred.append(column)

    return preferred[:5] or list(frame.columns[:5])


def _filter_description(filter_result: dict[str, Any], date_result: dict[str, Any]) -> str:
    """Describe filters applied to the answer."""
    parts = [f"{item['column']} = {item['value']}" for item in filter_result.get("filters", [])]

    if date_result.get("applied"):
        parts.append(date_result.get("description", "filtre date"))

    return ", ".join(parts)


def _looks_like_date_column(column: str, series: pd.Series) -> bool:
    """Detect date columns by name or by parsable values."""
    normalized_column = _normalize(str(column))

    if any(term in normalized_column for term in COLUMN_ALIASES["date"]):
        return True

    if pd.api.types.is_numeric_dtype(series):
        return False

    parsed = pd.to_datetime(series, errors="coerce")
    return parsed.notna().sum() >= max(1, int(len(series.dropna()) * 0.6))


def _tokens(value: str) -> list[str]:
    """Split normalized text into searchable tokens."""
    return re.findall(r"[a-z0-9]+", value)


def _normalize(value: Any) -> str:
    """Lowercase text and remove accents for robust matching."""
    normalized = unicodedata.normalize("NFKD", str(value))
    return "".join(character for character in normalized if not unicodedata.combining(character)).lower()


def _expand_question(normalized_question: str) -> str:
    """Add common multilingual value synonyms without hardcoding complete questions."""
    synonym_groups = [
        ["actif", "actifs", "active"],
        ["inactif", "inactifs", "inactive"],
        ["conge", "absence", "leave"],
        ["recrute", "recrutes", "recrutees", "embauche", "embauches", "hire"],
    ]
    expanded = normalized_question

    for group in synonym_groups:
        if any(term in normalized_question for term in group):
            expanded += " " + " ".join(group)

    return expanded


def _dedupe(values: list[Any]) -> list[Any]:
    """Preserve order while removing duplicates."""
    seen = set()
    result = []

    for value in values:
        key = str(value)
        if key not in seen:
            seen.add(key)
            result.append(value)

    return result


def _dedupe_filters(filters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate filters."""
    seen = set()
    result = []

    for item in filters:
        key = (str(item["column"]), str(item["value"]))
        if key not in seen:
            seen.add(key)
            result.append(item)

    return result
