from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def tokenize(text: str) -> list[str]:
    normalized = normalize_text(text)
    ascii_tokens = re.findall(r"[a-z0-9_]+", normalized)
    cjk_chars = re.findall(r"[\u4e00-\u9fff]", normalized)
    cjk_bigrams = ["".join(cjk_chars[i : i + 2]) for i in range(len(cjk_chars) - 1)]
    return ascii_tokens + cjk_chars + cjk_bigrams


def notice_search_text(notice: dict[str, Any]) -> str:
    publish_time = str(notice.get("publish_time") or "")
    sender_id = str(notice.get("sender_id") or "")
    content = str(notice.get("content") or "")
    return f"{publish_time} {sender_id} {content}"


def keyword_score(query: str, notice: dict[str, Any]) -> float:
    query_tokens = tokenize(query)
    if not query_tokens:
        return 0.0
    content = normalize_text(notice_search_text(notice))
    content_tokens = Counter(tokenize(content))
    score = 0.0
    for token in query_tokens:
        if not token:
            continue
        if token in content:
            score += 2.0
        score += min(content_tokens.get(token, 0), 3) * 0.5
    return score / max(len(query_tokens), 1)


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def search_announcements(
    query: str,
    notices: list[dict[str, Any]],
    *,
    vectors: dict[str, list[float]] | None = None,
    query_vector: list[float] | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    scored: list[tuple[float, dict[str, Any]]] = []
    vectors = vectors or {}
    for notice in notices:
        local_id = str(notice.get("local_id") or "")
        lexical = keyword_score(query, notice)
        semantic = 0.0
        if query_vector and local_id in vectors:
            semantic = cosine_similarity(query_vector, vectors[local_id])
        score = lexical + semantic * 3.0
        if score > 0:
            enriched = dict(notice)
            enriched["_score"] = round(score, 4)
            enriched["_lexical_score"] = round(lexical, 4)
            enriched["_semantic_score"] = round(semantic, 4)
            scored.append((score, enriched))

    scored.sort(
        key=lambda item: (
            item[0],
            int(item[1].get("publish_time") or 0),
        ),
        reverse=True,
    )
    return [item[1] for item in scored[:top_k]]


def format_notice_brief(notice: dict[str, Any], index: int | None = None) -> str:
    prefix = f"[{index}] " if index is not None else ""
    local_id = str(notice.get("local_id") or "")[:8]
    publish_time = notice.get("publish_time") or "unknown"
    sender_id = notice.get("sender_id") or "unknown"
    content = str(notice.get("content") or "").strip()
    if len(content) > 500:
        content = content[:500] + "..."
    return (
        f"{prefix}id={local_id} publish_time={publish_time} sender={sender_id}\n"
        f"{content}"
    )
