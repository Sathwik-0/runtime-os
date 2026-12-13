# Sample Output — RAG Pipeline (T3 AI_SYSTEMS)

> **Note:** this is not a recorded run of the current pipeline. It shows the shape of the output; the cost, duration and tool results are illustrative.

**Task:** RAG pipeline over PDFs. Chunk with overlap, pgvector, reranking, citations.
**Tier:** T3 | **Mode:** AI_SYSTEMS | **Cost:** $0.18 | **Duration:** 89s

## Files Produced
```
rag-pipeline/
├── tests/test_retrieval.py   ← TDD: written before implementation
├── ingest.py                 ← chunk_with_overlap(size=512, overlap=64)
├── query.py                  ← embed → search → rerank → generate → cite
├── evals/golden.json         ← 20 Q&A pairs for regression testing
└── Dockerfile
```

## Key Pattern
```python
# Chunking with overlap — never chunk without overlap
def chunk_with_overlap(text: str, size: int = 512, overlap: int = 64) -> list[str]:
    tokens = tokenize(text)
    return [detokenize(tokens[i:i+size]) for i in range(0, len(tokens), size-overlap)]
```

## Validation
```
[ruff]     PASSED  [mypy]     PASSED
[pytest]   PASSED — 8/8 tests
[deepeval] PASSED — 18/20 golden cases (90% ✅ threshold met)
```
