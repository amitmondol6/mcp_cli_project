import os
from pathlib import Path
from typing import Literal, Optional

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.prompts import base
from pydantic import Field

load_dotenv(Path(__file__).resolve().parent / ".env")

server = FastMCP("DocStoreMCP", log_level="ERROR")

GNEWS_BASE_URL = "https://gnews.io/api/v4"

SUPPORTED_LANGUAGES = {
    "ar": "Arabic", "zh": "Chinese", "nl": "Dutch", "en": "English",
    "fr": "French", "de": "German", "el": "Greek", "hi": "Hindi",
    "it": "Italian", "ja": "Japanese", "ml": "Malayalam", "mr": "Marathi",
    "no": "Norwegian", "pt": "Portuguese", "ro": "Romanian", "ru": "Russian",
    "es": "Spanish", "sv": "Swedish", "ta": "Tamil", "te": "Telugu", "uk": "Ukrainian",
}

SUPPORTED_COUNTRIES = {
    "au": "Australia", "br": "Brazil", "ca": "Canada", "cn": "China",
    "eg": "Egypt", "fr": "France", "de": "Germany", "gr": "Greece",
    "hk": "Hong Kong", "in": "India", "ie": "Ireland", "it": "Italy",
    "jp": "Japan", "nl": "Netherlands", "no": "Norway", "pk": "Pakistan",
    "pe": "Peru", "ph": "Philippines", "pt": "Portugal", "ro": "Romania",
    "ru": "Russian Federation", "sg": "Singapore", "es": "Spain",
    "se": "Sweden", "ch": "Switzerland", "tw": "Taiwan", "ua": "Ukraine",
    "gb": "United Kingdom", "us": "United States",
}


DOC_STORE: dict[str, str] = {
    "deposition.md": "This deposition records the sworn testimony of Angela Smith, P.E.",
    "report.pdf": "The report describes the current condition of a 20m condenser tower.",
    "financials.docx": "These financials summarise the project's budget and actual spending.",
    "outlook.pdf": "This document sets out the expected future performance of the system.",
    "plan.md": "The plan lists the stages for rolling out the project.",
    "spec.txt": "These specifications state the technical requirements for the equipment.",
}


def _require_doc(document_id: str) -> str:
    if document_id not in DOC_STORE:
        raise ValueError(f"No document found with id '{document_id}'")
    return DOC_STORE[document_id]


@server.tool(
    name="read_doc_contents",
    description="Fetch the full text of a document and return it as a string.",
)
def get_document_text(
    document_id: str = Field(description="Id of the document to read"),
):
    return _require_doc(document_id)


@server.tool(
    name="edit_document",
    description="Modify a document by swapping a given string in its text for a new string",
)
def update_document_text(
    document_id: str = Field(description="Id of the document to modify"),
    old_str: str = Field(
        description="Text to be replaced. Must match exactly, whitespace included"
    ),
    new_str: str = Field(description="Text that takes the place of the old text"),
):
    current = _require_doc(document_id)
    DOC_STORE[document_id] = current.replace(old_str, new_str)


def _validate_news_params(lang, country, max_articles, page) -> None:
    if lang and lang not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"Unsupported language '{lang}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
        )
    if country and country not in SUPPORTED_COUNTRIES:
        raise ValueError(
            f"Unsupported country '{country}'. Supported: {', '.join(SUPPORTED_COUNTRIES)}"
        )
    if max_articles is not None and not 1 <= max_articles <= 100:
        raise ValueError("max_articles must be between 1 and 100")
    if page is not None and page < 1:
        raise ValueError("page must be 1 or greater")


async def _gnews_request(endpoint: str, params: dict) -> dict:
    api_key = os.getenv("GNEWS_API_KEY")
    if not api_key:
        raise ValueError(
            "GNEWS_API_KEY environment variable is required. "
            "Get a free API key from https://gnews.io/"
        )
    params = {**params, "apikey": api_key}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{GNEWS_BASE_URL}/{endpoint}", params=params)
    except httpx.RequestError as e:
        raise RuntimeError(f"Network error connecting to GNews API: {e}") from e

    if response.status_code != 200:
        try:
            detail = response.json().get("errors", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(f"GNews API error {response.status_code}: {detail}")
    return response.json()


@server.tool(
    name="search_news",
    description=(
        "Search news articles by keywords using the GNews API. Supports AND, OR, NOT "
        "operators and quoted exact phrases, e.g. '\"Apple iPhone\" AND NOT Samsung'."
    ),
)
async def search_news(
    q: str = Field(description="Search keywords"),
    lang: Optional[str] = Field(default=None, description="2-letter language code, e.g. 'en'"),
    country: Optional[str] = Field(default=None, description="2-letter country code, e.g. 'us'"),
    max_articles: int = Field(default=10, description="Number of articles to return (1-100)"),
    search_in: Optional[str] = Field(
        default=None, description="Fields to search: title, description, content (comma-separated)"
    ),
    nullable: Optional[str] = Field(
        default=None, description="Fields allowed to be null: description, content, image (comma-separated)"
    ),
    date_from: Optional[str] = Field(
        default=None, description="Earliest publish date, ISO 8601 (YYYY-MM-DDTHH:MM:SSZ)"
    ),
    date_to: Optional[str] = Field(
        default=None, description="Latest publish date, ISO 8601 (YYYY-MM-DDTHH:MM:SSZ)"
    ),
    sortby: Literal["publishedAt", "relevance"] = Field(
        default="publishedAt", description="Sort by publication date or relevance"
    ),
    page: int = Field(default=1, description="Page number for pagination"),
):
    _validate_news_params(lang, country, max_articles, page)
    params = {"q": q, "max": max_articles, "sortby": sortby, "page": page}
    optional = {
        "lang": lang,
        "country": country,
        "in": search_in,
        "nullable": nullable,
        "from": date_from,
        "to": date_to,
    }
    params.update({k: v for k, v in optional.items() if v})

    result = await _gnews_request("search", params)
    return {
        "query": q,
        "totalArticles": result.get("totalArticles", 0),
        "articles": result.get("articles", []),
    }


@server.tool(
    name="get_top_headlines",
    description="Get current top headlines from the GNews API for a given news category.",
)
async def get_top_headlines(
    category: Literal[
        "general", "world", "nation", "business", "technology",
        "entertainment", "sports", "science", "health",
    ] = Field(default="general", description="News category"),
    lang: Optional[str] = Field(default=None, description="2-letter language code, e.g. 'en'"),
    country: Optional[str] = Field(default=None, description="2-letter country code, e.g. 'us'"),
    max_articles: int = Field(default=10, description="Number of articles to return (1-100)"),
    nullable: Optional[str] = Field(
        default=None, description="Fields allowed to be null: description, content, image (comma-separated)"
    ),
    date_from: Optional[str] = Field(
        default=None, description="Earliest publish date, ISO 8601 (YYYY-MM-DDTHH:MM:SSZ)"
    ),
    date_to: Optional[str] = Field(
        default=None, description="Latest publish date, ISO 8601 (YYYY-MM-DDTHH:MM:SSZ)"
    ),
    q: Optional[str] = Field(default=None, description="Extra keywords to filter headlines"),
    page: int = Field(default=1, description="Page number for pagination"),
):
    _validate_news_params(lang, country, max_articles, page)
    params = {"category": category, "max": max_articles, "page": page}
    optional = {
        "lang": lang,
        "country": country,
        "nullable": nullable,
        "from": date_from,
        "to": date_to,
        "q": q,
    }
    params.update({k: v for k, v in optional.items() if v})

    result = await _gnews_request("top-headlines", params)
    return {
        "category": category,
        "totalArticles": result.get("totalArticles", 0),
        "articles": result.get("articles", []),
    }


@server.resource("docs://documents", mime_type="application/json")
def all_document_ids() -> list[str]:
    return list(DOC_STORE)


@server.resource("docs://documents/{document_id}", mime_type="text/plain")
def document_resource(document_id: str) -> str:
    return _require_doc(document_id)


@server.prompt(
    name="format",
    description="Converts the document's contents into Markdown formatting.",
)
def markdown_rewrite_prompt(
    document_id: str = Field(description="Id of the document to reformat"),
) -> list[base.Message]:
    instructions = f"""
    Your task is to rewrite a document using markdown syntax.

    The id of the document to rewrite is:
    <document_id>
    {document_id}
    </document_id>

    Use headings, bullet lists, tables and similar markdown elements where they help. You may add some extra wording, but the meaning of the document must stay the same.
    Apply the changes with the 'edit_document' tool. Once the edit is done, reply with the final text of the document only, with no explanation of what you changed.
    """

    return [base.UserMessage(instructions)]


if __name__ == "__main__":
    server.run(transport="stdio")
