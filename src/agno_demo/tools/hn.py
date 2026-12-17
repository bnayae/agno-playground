"""Hacker News search through the free HN Algolia API (HackerNewsTools cannot search)."""

import html
import json
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

HN_SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
HN_TIMEOUT_S = 15
HN_HITS = 8
TEXT_LIMIT = 300

HnKind = Literal["story", "comment"]

_TAG = re.compile(r"<[^>]+>")


class _Hit(BaseModel):
    title: str | None = None
    comment_text: str | None = None
    created_at: str = ""


class _Reply(BaseModel):
    hits: list[_Hit]


def _clean(text: str) -> str:
    return html.unescape(_TAG.sub("", text)).strip()[:TEXT_LIMIT]


def hn_search(query: str, kind: HnKind, client: httpx.Client | None = None) -> str:
    """Search HN by date. Errors come back as text, so an Analyst run never ends on them."""
    params = {"query": query, "tags": kind, "hitsPerPage": HN_HITS}
    try:
        if client is None:
            with httpx.Client(timeout=HN_TIMEOUT_S) as own:
                response = own.get(HN_SEARCH_URL, params=params)
        else:
            response = client.get(HN_SEARCH_URL, params=params, timeout=HN_TIMEOUT_S)
        response.raise_for_status()
        reply = _Reply.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as error:
        return f"HN search failed: {type(error).__name__}: {str(error)[:200]}"
    items: list[dict[str, str]] = []
    for hit in reply.hits:
        if kind == "story" and hit.title:
            items.append({"title": _clean(hit.title), "created_at": hit.created_at})
        elif kind == "comment" and hit.comment_text:
            items.append({"text": _clean(hit.comment_text), "created_at": hit.created_at})
    if not items:
        return f"No HN results for {query}"
    return json.dumps(items)


def hn_stories(query: str) -> str:
    """Recent Hacker News stories that mention the query (use the company name)."""
    return hn_search(query, "story")


def hn_comments(query: str) -> str:
    """Recent Hacker News comments that mention the query (use the company name)."""
    return hn_search(query, "comment")
