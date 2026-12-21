"""Educational lexical hybrid retrieval: BM25 + TF-IDF cosine + RRF."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import cast


TOKEN_RE = re.compile(r"[a-zA-Z0-9+#.]+|[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    """Keep English terms and split Chinese runs into overlapping bigrams."""
    tokens: list[str] = []
    for token in TOKEN_RE.findall(text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", token):
            if len(token) == 1:
                tokens.append(token)
            else:
                tokens.extend(token[i : i + 2] for i in range(len(token) - 1))
        else:
            tokens.append(token)
    return tokens


def _bm25(query_tokens: list[str], documents: list[list[str]]) -> list[float]:
    if not documents:
        return []
    frequencies = [Counter(document) for document in documents]
    terms = set(token for document in documents for token in document)
    document_frequency = {
        token: sum(token in frequency for frequency in frequencies)
        for token in terms
    }
    average_length = sum(map(len, documents)) / len(documents) or 1
    k1, b = 1.5, 0.75
    scores: list[float] = []
    for document, frequency in zip(documents, frequencies):
        score = 0.0
        for token in query_tokens:
            count = frequency[token]
            if not count:
                continue
            df = document_frequency[token]
            inverse = math.log(1 + (len(documents) - df + 0.5) / (df + 0.5))
            denominator = count + k1 * (1 - b + b * len(document) / average_length)
            score += inverse * count * (k1 + 1) / denominator
        scores.append(score)
    return scores


def _tfidf_cosine(query_tokens: list[str], documents: list[list[str]]) -> list[float]:
    """Score sparse TF-IDF vectors; this is lexical similarity, not an embedding."""
    if not documents:
        return []

    frequencies = [Counter(document) for document in documents]
    document_frequency = Counter(
        token for frequency in frequencies for token in frequency
    )
    document_count = len(documents)

    def weight(count: int, token: str) -> float:
        inverse = math.log(
            (document_count + 1) / (document_frequency[token] + 1)
        ) + 1
        return count * inverse

    query_counts = Counter(query_tokens)
    query_vector = {
        token: weight(count, token) for token, count in query_counts.items()
    }
    query_norm = math.sqrt(sum(value * value for value in query_vector.values())) or 1

    scores: list[float] = []
    for frequency in frequencies:
        vector = {token: weight(count, token) for token, count in frequency.items()}
        norm = math.sqrt(sum(value * value for value in vector.values())) or 1
        dot = sum(
            value * vector.get(token, 0.0) for token, value in query_vector.items()
        )
        scores.append(dot / (query_norm * norm))
    return scores


def retrieve(query: str, chunks: list[dict], top_k: int = 5, rrf_k: int = 60) -> list[dict]:
    """Fuse BM25 and TF-IDF lexical rankings with RRF, then return top-k matches."""
    if top_k <= 0:
        return []
    if rrf_k <= 0:
        raise ValueError("rrf_k must be positive")

    query_tokens = tokenize(query)
    # ``keywords`` only help retrieval find a chunk; they are never shown or used as evidence.
    document_tokens = [tokenize(f"{chunk['text']} {chunk.get('keywords', '')}") for chunk in chunks]
    bm25_scores = _bm25(query_tokens, document_tokens)
    tfidf_scores = _tfidf_cosine(query_tokens, document_tokens)
    bm25_order = sorted(
        (i for i, score in enumerate(bm25_scores) if score > 0),
        key=lambda i: (-bm25_scores[i], chunks[i]["chunk_id"]),
    )
    tfidf_order = sorted(
        (i for i, score in enumerate(tfidf_scores) if score > 0),
        key=lambda i: (-tfidf_scores[i], chunks[i]["chunk_id"]),
    )
    bm25_rank = {index: rank for rank, index in enumerate(bm25_order, start=1)}
    tfidf_rank = {index: rank for rank, index in enumerate(tfidf_order, start=1)}

    rows = []
    for index, chunk in enumerate(chunks):
        bm25_contribution = (
            1 / (rrf_k + bm25_rank[index]) if index in bm25_rank else 0
        )
        tfidf_contribution = (
            1 / (rrf_k + tfidf_rank[index]) if index in tfidf_rank else 0
        )
        fused = bm25_contribution + tfidf_contribution
        if fused == 0:
            continue
        rows.append(
            {
                "chunk_id": chunk["chunk_id"],
                "bm25_score": round(bm25_scores[index], 6),
                "tfidf_cosine_score": round(tfidf_scores[index], 6),
                "rrf_score": round(fused, 8),
                "bm25_rank": bm25_rank.get(index),
                "tfidf_rank": tfidf_rank.get(index),
            }
        )
    return sorted(rows, key=lambda row: (-cast(float, row["rrf_score"]), row["chunk_id"]))[:top_k]
