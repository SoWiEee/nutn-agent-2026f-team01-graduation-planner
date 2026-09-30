"""Educational lexical retrieval: BM25 + a non-learned dense stub + RRF."""

from __future__ import annotations

import math
import re
from collections import Counter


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


def _dense_stub(query_tokens: list[str], documents: list[list[str]]) -> list[float]:
    """Cosine similarity over token counts; this is not a learned embedding."""
    query = Counter(query_tokens)
    query_norm = math.sqrt(sum(value * value for value in query.values())) or 1
    scores: list[float] = []
    for document in documents:
        vector = Counter(document)
        norm = math.sqrt(sum(value * value for value in vector.values())) or 1
        dot = sum(value * vector[token] for token, value in query.items())
        scores.append(dot / (query_norm * norm))
    return scores


def retrieve(query: str, chunks: list[dict], top_k: int = 5, rrf_k: int = 60) -> list[dict]:
    """Rank chunks with reciprocal-rank fusion and expose each teaching signal."""
    query_tokens = tokenize(query)
    document_tokens = [tokenize(chunk["text"]) for chunk in chunks]
    bm25_scores = _bm25(query_tokens, document_tokens)
    dense_scores = _dense_stub(query_tokens, document_tokens)
    bm25_order = sorted(range(len(chunks)), key=lambda i: (-bm25_scores[i], chunks[i]["chunk_id"]))
    dense_order = sorted(range(len(chunks)), key=lambda i: (-dense_scores[i], chunks[i]["chunk_id"]))
    bm25_rank = {index: rank for rank, index in enumerate(bm25_order, start=1)}
    dense_rank = {index: rank for rank, index in enumerate(dense_order, start=1)}

    rows = []
    for index, chunk in enumerate(chunks):
        fused = 1 / (rrf_k + bm25_rank[index]) + 1 / (rrf_k + dense_rank[index])
        rows.append(
            {
                "chunk_id": chunk["chunk_id"],
                "bm25_score": round(bm25_scores[index], 6),
                "dense_stub_score": round(dense_scores[index], 6),
                "rrf_score": round(fused, 8),
                "bm25_rank": bm25_rank[index],
                "dense_stub_rank": dense_rank[index],
            }
        )
    return sorted(rows, key=lambda row: (-row["rrf_score"], row["chunk_id"]))[:top_k]
